"""Check the live loopback HTTP server against a disposable database."""
import json
import tempfile
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen

from server import make_server


def run():
    with tempfile.TemporaryDirectory() as temp:
        with make_server(Path(temp) / "test.db", port=0) as app:
            thread = Thread(target=app.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{app.server_port}"

            def read(path, data=None):
                req = Request(base + path, data, {"Content-Type": "application/json"})
                with urlopen(req, timeout=4) as response:
                    return response.read()

            try:
                for path in ["/", "/app.js", "/style.css"]:
                    assert read(path), path
                ticket = "/api/route?text=reset%20password"
                assert json.loads(read(ticket))["label"] == "Access"
                read("/api/decisions", b'{"text":"reset password","label":"Review","version":0}')
                assert json.loads(read(ticket))["decision"]["version"] == 1
                print("Assets, prediction, save and read-back passed.")
            finally:
                app.shutdown()
                thread.join()


if __name__ == "__main__":
    run()
