import socket
import urllib.request
import webbrowser

import uvicorn

from app.main import FRONTEND_DIST, app

HOST = "127.0.0.1"
PORT = 8000
URL = f"http://{HOST}:{PORT}/"


class BrowserServer(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if not webbrowser.open(URL):
            raise RuntimeError("Could not open the default browser.")


def app_is_running():
    try:
        with urllib.request.urlopen(URL + "api/health", timeout=1) as response:
            return response.status == 200
    except OSError:
        return False


def main():
    if not (FRONTEND_DIST / "index.html").is_file():
        raise FileNotFoundError("Build the frontend before launching the app.")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server_socket:
        try:
            server_socket.bind((HOST, PORT))
        except OSError as error:
            if app_is_running():
                if not webbrowser.open(URL):
                    raise RuntimeError("Could not open the default browser.") from error
                return
            raise RuntimeError(f"Cannot start the app on port {PORT}.") from error

        server_socket.listen()
        server_socket.setblocking(False)
        server = BrowserServer(uvicorn.Config(app, host=HOST, port=PORT))
        server.run(sockets=[server_socket])


if __name__ == "__main__":
    main()
