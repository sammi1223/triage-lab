"""Loopback-only ticket lab. Run with python3 server.py."""
import json
import math
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from model import LABELS, REVIEW, ROUTER, evaluate

ROOT = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}


def connect(path):
    db = sqlite3.connect(path, timeout=3)
    db.row_factory = sqlite3.Row
    return db


def decisions(db):
    rows = db.execute("SELECT * FROM decisions ORDER BY rowid DESC LIMIT 30")
    return [dict(r) for r in rows]


def save(db, body):
    if not isinstance(body, dict):
        raise ValueError
    text, label, version = body["text"], body["label"], body["version"]
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 300:
        raise ValueError
    if label not in (*LABELS, REVIEW) or type(version) is not int or not 0 <= version < 2**62:
        raise ValueError
    text = text.strip()
    # The version check and write happen in one statement, even across connections.
    with db:
        if version == 0:
            result = db.execute("INSERT INTO decisions VALUES (?,?,1) ON CONFLICT DO NOTHING",
                                (text, label))
        else:
            result = db.execute("UPDATE decisions SET label=?, version=version+1 "
                                "WHERE text=? AND version=?", (label, text, version))
        return result.rowcount == 1


def cutoff(params):
    value = float(params.get("threshold", ["0.36"])[0])
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError
    return value


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Avoid logging ticket text in query strings.

    def send(self, code, data, kind="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def handle_api(self, method):
        if self.headers.get("Host") not in {f"{host}:{self.server.server_port}"
                                            for host in ("127.0.0.1", "localhost")}:
            return self.send(403, {"error": "Use the local URL"})
        url = urlsplit(self.path)
        params = parse_qs(url.query)
        if method == "GET" and url.path in ASSETS:
            filename, mime = ASSETS[url.path]
            return self.send(200, (ROOT / filename).read_bytes(), mime)
        if method == "GET" and url.path == "/api/evaluate":
            return self.send(200, evaluate(cutoff(params)))
        if method == "GET" and url.path == "/api/route":
            text = params["text"][0].strip()
            if not 1 <= len(text) <= 300:
                raise ValueError
            with closing(connect(self.server.db)) as db:
                row = db.execute("SELECT * FROM decisions WHERE text=?", (text,)).fetchone()
            return self.send(200, {**ROUTER.route(text, cutoff(params)),
                                   "decision": dict(row) if row else None})
        if url.path == "/api/decisions":
            with closing(connect(self.server.db)) as db:
                if method == "POST":
                    if self.headers.get_content_type() != "application/json":
                        return self.send(415, {"error": "Send JSON"})
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 4096:
                        raise ValueError
                    if not save(db, json.loads(self.rfile.read(size))):
                        return self.send(409, {"error": "Another review was saved. Reload this ticket."})
                return self.send(200, decisions(db))
        self.send(404, {"error": "Unknown route"})

    def dispatch(self):
        try:
            self.handle_api(self.command)
        except (ValueError, KeyError, TypeError):
            self.send(400, {"error": "Check text, threshold, label and version."})
        except sqlite3.Error:
            self.send(503, {"error": "Storage unavailable. Try again."})

    do_GET = do_POST = dispatch


def initialize(path):
    with closing(connect(path)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS decisions "
                   "(text TEXT PRIMARY KEY, label TEXT NOT NULL, version INTEGER NOT NULL)")


def make_server(path, port=8765):
    initialize(path)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.db = path
    return server


if __name__ == "__main__":
    with make_server(ROOT / "reviews.sqlite3") as app:
        print("Open http://127.0.0.1:8765")
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass
