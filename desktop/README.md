# Laboratory launch guide

This folder provides a Linux desktop icon so laboratory operators can start **Moving Chlamydomonas** with a single click, without opening a terminal or activating a virtual environment.

## 1. One-time workstation setup

From the repository root:

1. Build the frontend once (and again after any frontend update):
   ```bash
   cd frontend && npm ci && npm run build && cd ..
   ```
2. Make sure `backend/.venv` is installed, `backend/.env` is configured (see `backend/.env.example`), and at least one operator account exists (see the root [`README.md`](../README.md)).
3. Install the desktop launcher:
   ```bash
   ./desktop/install.sh
   ```
   On Ubuntu, if the icon on `~/Desktop` appears greyed out the first time, right-click it and select **Allow Launching**.

## 2. Daily use (no terminal)

- Click the **Moving Chlamydomonas** icon on the Desktop or in the Applications menu.
- The FastAPI backend starts silently on `http://127.0.0.1:8000` and opens the welcome page in the default browser.
- Clicking the icon again while the app is already running simply reopens the browser tab without starting a second server.

## 3. Stopping the application

Closing the browser tab does not stop the local server automatically. To stop the background backend cleanly:

- Right-click the **Moving Chlamydomonas** icon and choose **Stop Moving Chlamydomonas**; or
- Run `./desktop/launch.sh --stop`.

## 4. Uninstall and troubleshooting

- To remove the desktop entries: `./desktop/install.sh --uninstall`.
- **Frontend build missing**: run `cd frontend && npm run build`.
- **Port 8000 already in use**: stop the existing process or run
  `./desktop/launch.sh --stop` before launching again.
- **Manual terminal check**: run `./desktop/launch.sh` (or `./desktop/launch.sh &`) to inspect server logs directly.