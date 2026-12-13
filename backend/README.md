# Backend

## Batch aggregation (32.1)

`app.services.aggregate.aggregate_batch(data_dir, batch_id)` produces the batch's
scientific outputs from completed jobs, without running tracking or analysis again.
It uses the persisted batch parameters and each job's experiment snapshot, not the
current global experiment settings. The batch and job identities, unique IDs and
processing parameters must agree; inconsistent metadata fails preparation.

The service returns a JSON-serializable `AggregateResult`:

```json
{
  "status": "done",
  "error": null,
  "exp_ids": [49, 51],
  "plots": {"flux": null},
  "results": {"theta": null}
}
```

The example abbreviates the maps: `plots` contains all eight `PLOT_NAMES`, and
`results` all ten `RESULT_NAMES`. A null value means the output was published;
a string means that output failed. Preparation errors and no completed jobs return
`status: "error"`, a general message and empty maps. If every output fails, status
is also `error`. `done` allows partial output failures: consumers must inspect the
maps and expose only successful files. The batch runner alone persists the returned
object under `batch.json.aggregate`; individual job statuses are never changed.
Before aggregation, the runner retains the initial `pending` state.

Output paths, relative to `APP_DATA_DIR`, are:

```text
batches/<batch_id>/aggregate/input/    # staged legacy TXT, settings and reference TIFF
batches/<batch_id>/aggregate/results/  # <RESULT_NAMES entry>.csv
batches/<batch_id>/aggregate/plots/    # <PLOT_NAMES entry>.png
```

The directories are the file contract for the aggregated results endpoints (32.2).
They contain no videos or trajectory inputs. CSVs preserve the source fields and row
order, adding `exp_id` as the first column in batch order. A missing, malformed or
incompatible CSV prevents publication of that entire quantity; it never silently
omits a successful experiment. Header-only CSVs are valid. Plot preparation similarly
requires the relevant legacy TXT from every selected job, even where the core loader
would silently skip a missing file.

Plots retain the core's existing multi-experiment calculations and receive the batch
disc radius, time step and tumbling threshold. Density normalization uses the first
successful job's illumination snapshot, pixel scale and illumination centre. This
assumes a batch of comparable replicates; it introduces no new grouping rules. The
legacy illumination-zero convention is accommodated in staging by naming its copy
`illumination1.tiff`, without altering the source job.

Calls are serialized with the pipeline's process-local lock to protect Matplotlib.
Files are built in a unique temporary directory, closed before atomic replacement,
and old files absent from the new attempt are removed. Publication is atomic per file,
not a transaction across the entire directory. Filesystem publication failures raise
to the runner, which records an aggregation error; consumers must check batch state
before serving files. Invalid or unknown batch IDs raise `KeyError`.

FastAPI (Python 3.12). Every endpoint is served under `/api`.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload   # http://localhost:8000, API docs on /docs
pytest                          # tests
ruff check . && ruff format .   # lint and format
```

- `app/main.py`: builds the app, CORS, routers under `/api`.
- `app/config.py`: settings from `APP_*` environment variables (or `backend/.env`, never committed).
- `app/api/`: one file per group of endpoints.
- `tests/`: pytest tests; the `client` fixture gives a fresh app on a temporary data folder.

The frontend dev server (`frontend/`, port 5173) proxies `/api` to this backend on port 8000.
How to write tests and the team rules are in [`TESTING.md`](../TESTING.md).

## Built frontend launcher

For the launcher, first build the frontend from `frontend/` with `npm run build`.
Then run `python launch.py` from `backend/`. The backend serves the built interface and API
on `http://127.0.0.1:8000` and opens that address in the default browser. If the app is
already running, the launcher reuses it instead of starting another server. Stopping the
launcher process also stops its backend; closing a browser tab alone does not reliably stop
a server when using an arbitrary default browser.

## Users

Create the first user from `backend/` (the password is asked twice and never shown):

```bash
python -m app.users create operator
python -m app.users list
```

## Access tokens

`app.security` exports `create_access_token(username)` and `decode_access_token(token)`.
Tokens use HS256 with `sub` and UTC `exp` claims. Decoding returns the username;
invalid tokens raise `jwt.InvalidTokenError`, including `jwt.ExpiredSignatureError`.
The API authentication dependency is responsible for turning these errors into HTTP 401.

Set `APP_JWT_SECRET` through the environment or a local `.env` file before use;
the default `change-me` is only a local placeholder, not a deployment secret.
`APP_JWT_EXPIRE_MINUTES` defaults to 480. Tests may use a negative duration for expired tokens.

To configure a local secret, copy `.env.example` to `.env` and replace its placeholder
with a random value. Generate one from this directory with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Keep `.env` local; it is ignored by Git. The committed `.env.example` contains only a
placeholder, never a real signing secret.

## Lab folders (PHYSTUFF2D-150, 30.1)

On the lab workstation the app can find an experiment's files by its number instead of
asking for an upload. The folders are set with three optional variables, read by
`app.config.Settings`:

| Variable | Setting | Contains |
| --- | --- | --- |
| `APP_VIDEO_DIR` | `video_dir` | videos, e.g. `tAlgae49.avi` |
| `APP_TRAJECTORIES_DIR` | `trajectories_dir` | trajectories, e.g. `tAlgae49.txt` |
| `APP_ILLUMINATION_DIR` | `illumination_dir` | illumination images, e.g. `illumination14.tiff` |

Each defaults to `None` (not configured): nothing is looked up there. In the lab they can
all point to the same folder, for example in `backend/.env`:

```bash
APP_VIDEO_DIR=/home/<user>/nas_public/tAlgae_exp/
APP_TRAJECTORIES_DIR=/home/<user>/nas_public/tAlgae_exp/
APP_ILLUMINATION_DIR=/home/<user>/nas_public/tAlgae_exp/
```

Leave a variable unset rather than empty: an empty value is read as the current folder.

## Pre-job upload storage (PHYSTUFF2D-130)

`app.services.uploads` saves opaque bytes independently of jobs:

```python
from io import BytesIO
from pathlib import Path

from app.services.uploads import UploadTooLarge, save_upload, upload_path

data_dir = Path("data")  # endpoints pass get_settings().data_dir
upload_id = save_upload(data_dir, BytesIO(b"example"), "video.avi", max_bytes=1024)
content = upload_path(data_dir, upload_id)  # Path to the saved file
assert content.read_bytes() == b"example"
```

The layout is `uploads/<12-lowercase-hex-id>/content` plus `meta.json`, for example
`{"filename": "video.avi", "size_bytes": 7, "created_at": "2026-11-09T12:00:00+00:00"}`.
The original filename is metadata only; physical content has a fixed name without a suffix.
Metadata is published atomically after content is closed and marks completion.

The service reads at most 1 MiB per call, from the current stream position, without
closing or rewinding it. It accepts empty streams and does not validate media formats.
`max_bytes=None` imposes no limit; equality is allowed, zero allows only empty streams,
and a negative limit raises `ValueError` before touching disk. Exceeding the limit raises
`UploadTooLarge` (a `ValueError`). Failed saves remove only their newly created directory;
I/O errors propagate. If cleanup itself fails, the original error retains a diagnostic note.

`upload_path` raises `KeyError` for invalid IDs, unknown uploads, missing content or missing
metadata. Malformed metadata JSON raises `json.JSONDecodeError`; other I/O errors propagate.
Readers never derive a path from metadata. Video/TIFF validation, configured size limits,
HTTP error mapping and canonical experiment/job copies belong to the consuming endpoints.

## Experiment illumination upload (PHYSTUFF2D-145, 16.3)

`POST /api/experiments/{exp_id}/illumination` requires a Bearer token and multipart field
`file`. `.tif`/`.tiff` extensions are case insensitive; bytes are not decoded or converted.
For experiment 49 (`ill=14`), success is `201 {"ill":14,"filename":"illumination14.tiff"}`.
Missing files/names or unsupported extensions return 422, empty files 400, unknown
experiments 404, and missing/invalid tokens 401. No illumination size limit is introduced.

The real pre-job storage service retains completed uploads and metadata. Its suffixless
`content` is copied in 1 MiB blocks to a unique temporary in
`APP_DATA_DIR/experiments/illumination`, then published with `os.replace`. Failed copies or
publication preserve the previous canonical file and remove the temporary; internal storage
errors return a generic 500. Concurrent successful uploads for the same `ill` share one file:
the last publication wins. Experiment settings are unchanged.

The canonical name always uses `ill`, including `illumination0.tiff` for zero. The current
core maps zero to `illumination1.tiff`; resolving that discrepancy belongs to job/core
integration, and zero is not yet usable end to end through the canonical file alone.
For 20.3, use this directory when the job has no illumination attached. For 16.4, call the
endpoint after saving the experiment and show the returned filename; the form is separate.

## Illumination ring for the preview (PHYSTUFF2D-163, 35.2)

`GET /api/experiments/{exp_id}/illumination/ring` returns, in pixels of the illumination
image (same size as the frames, origin top left), the fitted ring (`center_x`, `center_y`,
`radius`, `inner_radius`, `outer_radius`; `null` when `lin` = 1), `width`, `height` and
`mask`, a transparent PNG data URL with the lit area in yellow. 404 / 422 on missing / bad image.

## Detection preview (PHYSTUFF2D-120, 10.1–10.2)

`app.services.preview` shows the cells found on one frame, before the full tracking:

- `detect_frame(video_path, frame, params)` reads only that frame and returns it with the
  positions found by `tp.locate`, using the same channel, background method, `diameter`,
  `minmass` and `invert` as the tracking. A frame outside the video raises `ValueError`.
- `render_png(frame, positions, diameter)` returns a PNG of the frame, with the same size,
  and a red circle of radius `diameter` around each cell.
- `frame_count(video_path)` returns how many frames the tracking reads, from the video
  metadata only; the preview never offers a frame past this count.
- `raw_frame_png(video_path, frame, channel)` returns one frame as PNG, without detection,
  reading only that frame. A frame outside the video raises `ValueError`.

The preview estimates the background on a sample of `BACKGROUND_SAMPLE_SIZE` frames
instead of the whole video, so its result can differ slightly from the full tracking.

Raw frames for the preview (35.1), without loading the whole video:

- `GET /api/videos/{video_id}/frames` returns `{"frame_count": N}`.
- `GET /api/videos/{video_id}/frames/{frame}` returns the frame as `image/png`;
  404 if the video does not exist, 422 if the frame is outside the video.

## TIF stacks in preview and tracking (PHYSTUFF2D-179, 36.2)

Preview and tracking open the media with `open_frames` (36.1), so `.avi` videos and
`.tif`/`.tiff` stacks (one multi-page file or a folder) work alike:

- The preview reads only the frames it needs, one at a time.
- `check_video` returns `(frames, fps)`; `fps` is `None` for a TIF stack.
- `run_tracking` keeps the lab path for `.avi` (whole video in RAM, same results as before).
  A TIF stack is never loaded whole: the background is computed one frame at a time and
  the cells are located in blocks of `LOCATE_CHUNK_SIZE` frames.
- With `background_method="median"`, a TIF stack uses an even sample of
  `BACKGROUND_SAMPLE_SIZE` frames, since an exact median needs every frame in RAM.
  `mean` is exact.

## Tracking engines comparison (38.4)

`scripts/compare_engines.py` runs the classic (Trackpy) and deep learning (U-Net + LAP)
engines on the same video, with the same lab defaults, and writes `comparison.md`:

    python scripts/compare_engines.py <video> <out_dir> [--model-dir DIR] [--um-per-px X]

Both engines write the same trajectory file (`frame,y,x,particle`), so the physical
analysis downstream is unchanged. Agreement is the share of classic detections that the
deep learning engine also finds within `MATCH_RADIUS_PX` (3 px) in the same frame.

Results on experiment <N> (workstation, GPU <model>):

| Engine | Time (s) | Frames | Cells per frame | Trajectories | Mean track length |
|---|---|---|---|---|---|
| classic | | | | | |
| deep_learning | | | | | |

Agreement: …