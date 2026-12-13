# Moving Chlamydomonas

Web application (FastAPI + React) for tracking and physical analysis of *Chlamydomonas* algae cells.

## Repository layout

- `backend/` — FastAPI API, services, authentication, tests, and the unmodified laboratory physics core (`backend/core/`).
- `frontend/` — React 19 + Vite interface.
- `desktop/` — Linux one-click `.desktop` launcher, application icon, and laboratory operator guide.
- `legacy-code/` — Original laboratory reference code kept intact for regression testing.

## Main features

- **Single and batch processing**: enter one experiment ID or a list/range (e.g. `49, 51-55`) with automatic file discovery from the configured workstation folder.
- **AVI videos and TIF stacks**: reads `.avi` videos and `.tif`/`.tiff` stacks one frame at a time without loading entire stacks into RAM.
- **Integrated preview viewer**: frame slider over raw frames, illumination ring overlay, debounced cell markers, and manual tracking parameters with validation.
- **Selectable tracking engine**: choose between **Classic (Trackpy)** and **Deep learning (GPU)** (`U-Net + LAP`) with unchanged downstream physical analysis, plots, CSV exports, and optional trajectory GIFs.
- **One-click launch**: starts the backend silently, serves the built frontend on `http://127.0.0.1:8000`, and opens the browser without a terminal.

## First setup and operator account

From `backend/`, create the Python 3.12 virtual environment, install dependencies, configure `.env`, and create the first operator account:

```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m app.users create operator
```

Edit `backend/.env` (as `backend/.env.example`) and replace `APP_JWT_SECRET` with a random secret. Passwords are never stored in plain text (Argon2id). To list existing accounts:

```bash
python -m app.users list
```

### Optional GPU tracking setup (U-Net + LAP)

On a CUDA workstation, from `backend/`, install the optional PyTorch/deeplay dependencies inside the same virtual environment:

```bash
pip install -r requirements-unet.txt
```

Model weights (`chlamy_unet_v1`) are resolved from the `CHLAMY_UNET_MODELS` environment variable (or `APP_UNET_MODEL_DIR` in `backend/.env`, falling back to `backend/models/`).

> **Important (laboratory NAS):** treat the shared laboratory NAS strictly as **read-only**. Keep `APP_DATA_DIR` pointing to a local directory on the workstation (default: `backend/data/`) so jobs, batches, plots, and exports are never written to the NAS.

## Running the application

### Laboratory one-click launcher (Linux)

Build the frontend once and install the desktop icon — see [`desktop/README.md`](desktop/README.md) for the full operator guide and [`backend/README.md`](backend/README.md) for launcher details.

### Development mode

Start backend and frontend in two terminals:

```bash
# Terminal 1 — Backend (http://127.0.0.1:8000)
cd backend && source .venv/bin/activate
MPLBACKEND=Agg uvicorn app.main:app --reload
```

```bash
# Terminal 2 — Frontend (http://localhost:5173)
cd frontend && npm ci && npm run dev
```

## Testing and CI

`.github/workflows/ci.yml` runs on every pull request and verifies both backend and frontend:

- **Backend**: `ruff check .`, `ruff format --check .`, and `pytest` with coverage.
- **Frontend**: `npm run lint`, `npm test`, and `npm run build`.

See [`TESTING.md`](TESTING.md) for testing rules and [`frontend/README.md`](frontend/README.md) / [`backend/README.md`](backend/README.md) for component-specific details.

## How we work

- `main` is protected: every change goes through a small pull request (< 200 lines) with green CI and teammate approval, merged with squash merge.
- PR titles start with the Jira key (e.g. `PHYSTUFF2D-173: 39.3 ...`).
- Code, comments, UI text, and repository documentation are in English.
