# Laboratory launch guide

This folder provides a Linux desktop icon so laboratory operators can start **Moving Chlamydomonas** with a single click, without opening a terminal or activating a virtual environment.

## 1. One-time workstation setup

From the repository root (cloned inside a dedicated local folder on the workstation):

1. Build the frontend once (and again after any frontend update):
   ```bash
   cd frontend && npm ci && npm run build && cd ..
   ```
2. Make sure `backend/.venv` is installed (`requirements.txt`, plus `requirements-unet.txt` on the GPU workstation), `backend/.env` is configured (see `backend/.env.example`), and at least one operator account exists (see the root [`README.md`](../README.md)).
3. Keep `APP_DATA_DIR` on the local workstation disk (default `backend/data/`). **Never write to the shared laboratory NAS**: the NAS is strictly read-only (used only to read U-Net model weights via `CHLAMY_UNET_MODELS` and input experiment files).
4. Install the desktop launcher:
   ```bash
   ./desktop/install.sh
   ```
   The installer places the launcher in `~/.local/share/applications/` and in your localized desktop folder. On Ubuntu, if the desktop icon appears greyed out the first time, right-click it and select **Allow Launching**.

## 2. Daily use (no terminal)

- Click the **Moving Chlamydomonas** icon on the Desktop or in the Applications menu.
- The FastAPI backend starts silently on `http://127.0.0.1:8000` and opens the login page in the default browser.
- Clicking the icon again while the app is already running simply reopens the browser tab without starting a second server.
- After logging in, click **Settings** in the top header to set the base workstation folder containing your experiment files (so videos, trajectories, and illumination images are found automatically by experiment ID).

## 3. Stopping the application

Closing the browser tab does not stop the local server automatically. To stop the background backend cleanly:

- Right-click the **Moving Chlamydomonas** icon and choose **Stop Moving Chlamydomonas**; or
- Run `./desktop/launch.sh --stop`.

## 4. Uninstall and troubleshooting

- To remove the desktop entries: `./desktop/install.sh --uninstall`.
- **Frontend build missing**: run `cd frontend && npm run build`.
- **Port 8000 already in use**: stop the existing process or run `./desktop/launch.sh --stop` before launching again.
- **Deep learning (GPU) unavailable**: verify `requirements-unet.txt` is installed in `backend/.venv` and that `CHLAMY_UNET_MODELS` (or `APP_UNET_MODEL_DIR`) points to the model folder.
- **Manual terminal check**: run `./desktop/launch.sh` (or `./desktop/launch.sh &`) to inspect server logs directly.
