"""/healthz: the state of the app and its version, for the container health check and for
dev-kit deploy, which waits until it reports the version it deployed.

200 {"status": "ok", "version": "x.y.z"} while the app is authorized and the last run of every
playlist succeeded; 503 with "status" "unauthorized" before the one-time authorization and
"failing" while the last run of any playlist failed (or status.json can't be read). Names and
errors stay in status.json and the log: the endpoint may be reachable from the network.
"""

import json
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version

from spotify_playlist_backup.settings import DataDir


def health(data_dir: DataDir) -> dict[str, str]:
    if not data_dir.token.exists():
        status = "unauthorized"
    elif not data_dir.status.exists():
        # no run yet
        status = "ok"
    else:
        try:
            with open(data_dir.status, encoding="utf-8") as file:
                jobs = json.load(file)
            ok = all(job["ok"] is True for job in jobs.values())
        except OSError, ValueError, TypeError, KeyError, AttributeError:
            ok = False

        status = "ok" if ok else "failing"

    return {"status": status, "version": version("spotify-playlist-backup")}


def make_server(data_dir: DataDir, host: str, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        server_version = "spotify-playlist-backup"
        sys_version = ""
        # a connection that sends nothing must not hold its thread for good
        timeout = 5

        def do_GET(self) -> None:
            if self.path != "/healthz":
                self.send_error(HTTPStatus.NOT_FOUND)
                return

            body = health(data_dir)
            ok = body["status"] == "ok"
            payload = json.dumps(body).encode()

            self.send_response(HTTPStatus.OK if ok else HTTPStatus.SERVICE_UNAVAILABLE)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            # the health check calls every 30 seconds; keep the log for the archive runs
            pass

    return ThreadingHTTPServer((host, port), Handler)


def serve_in_background(data_dir: DataDir, host: str, port: int) -> ThreadingHTTPServer:
    server = make_server(data_dir, host, port)
    threading.Thread(target=server.serve_forever, name="healthz", daemon=True).start()

    return server
