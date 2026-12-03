"""CyberSafe AI - web server (Python standard library only).

Run:  python server.py            (then open http://localhost:8000)
      python server.py --port 9000 --open

Routes:
    GET  /                 -> static/index.html (and other files in static/)
    POST /api/chat         -> {"message": "..."}  => answer or news result
    GET  /api/news?q=topic -> news search
    GET  /api/health       -> {"ok": true}
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import news
from nlp import NLPEngine

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
MAX_BODY = 4096
MAX_MESSAGE = 500

engine = NLPEngine(ROOT / "knowledge.json")


class Handler(BaseHTTPRequestHandler):
    server_version = "CyberSafe/1.0"

    # ---- helpers ----
    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store" if ctype.startswith("application/json") else "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")

    def log_message(self, fmt, *args):  # quieter console
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    # ---- routes ----
    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/api/health":
            return self._json(200, {"ok": True})
        if url.path == "/api/news":
            q = parse_qs(url.query).get("q", [""])[0][:MAX_MESSAGE]
            return self._json(200, news.search_news(q.strip().lower()))
        return self._static(url.path)

    def do_POST(self):
        if urlparse(self.path).path != "/api/chat":
            return self._json(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY:
            return self._json(400, {"error": "invalid request size"})
        try:
            message = str(json.loads(self.rfile.read(length)).get("message", ""))[:MAX_MESSAGE]
        except (json.JSONDecodeError, AttributeError):
            return self._json(400, {"error": "invalid JSON"})

        reply = engine.respond(message)
        if reply["type"] == "news":
            reply.update(news.search_news(reply["topic"]))
            reply["type"] = "news"
        return self._json(200, reply)

    def _static(self, path: str) -> None:
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        target = (STATIC / rel).resolve()
        if STATIC.resolve() not in target.parents or not target.is_file():
            return self._send(404, b"Not found", "text/plain; charset=utf-8")
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        self._send(200, target.read_bytes(), ctype)


def main() -> None:
    ap = argparse.ArgumentParser(description="CyberSafe AI server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--open", action="store_true", help="open the browser")
    args = ap.parse_args()

    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    url = f"http://{args.host}:{args.port}"
    print(f"CyberSafe AI running at {url}  (Ctrl+C to stop)")
    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
