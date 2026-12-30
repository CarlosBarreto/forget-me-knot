"""HTTP layer. Run: python -m forget_me_knot.server --port 8080"""

import argparse
import gzip
import hashlib
import html
import io
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlparse

import segno

from .connectors import connect, connect_reader
from .covers import COVERS, USUAL
from .phrases import PHRASES
from .service import Limits, Problem, Service

STATIC = Path(__file__).parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".jpg": "image/jpeg",
         ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".wav": "audio/wav",
         ".woff2": "font/woff2", ".bin": "application/octet-stream", ".txt": "text/plain; charset=utf-8"}
VERSION = hashlib.sha256(b"".join(p.read_bytes() for p in sorted(STATIC.iterdir()) if p.is_file())).hexdigest()[:10]
MAX_JSON, MAX_PHOTO, MAX_AUDIO = 20_000, 4_000_000, 13_000_000
E, S = r"/api/events/([\w-]+)", r"/stories/([\w-]+)"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 90
    service: Service = None

    ROUTES = [
        ("GET", r"/api/health", lambda h: {"speech": h.service.speech.name, "box": bool(h.service.box),
                                           "demo": os.environ.get("FMK_DEMO_EVENT", ""), "covers": COVERS, "usual": USUAL}),
        ("POST", r"/api/events", lambda h: (h.count(), h.service.create_event(h.json()))[1]),
        ("GET", r"/api/notes/([0-9a-f]{20})", lambda h, n: h.service.note(n)),
        ("POST", E + "/cover", lambda h, e: h.service.set_cover(e, h.key(), h.json().get("cover"))),
        ("GET", E, lambda h, e: h.service.invitation(e)),
        ("GET", E + "/album", lambda h, e: h.service.album(e)),
        ("GET", E + "/desk", lambda h, e: h.service.desk(e, h.key())),
        ("POST", E + "/stories", lambda h, e: (h.count(), h.service.start_story(e, h.json()))[1]),
        ("PUT", E + S + "/photo", lambda h, e, s: h.service.add_photo(e, s, h.token(), h.body(MAX_PHOTO))),
        ("POST", E + S + "/takes", lambda h, e, s: h.service.add_take(e, s, h.token(), h.body(MAX_AUDIO),
                                                                              h.headers.get("X-Take"))),
        ("POST", E + "/try", lambda h, e: (h.count(), h.service.try_take(e, h.headers.get("X-Consent"), h.body(MAX_AUDIO),
                                                                             h.headers.get("X-Before")))[1]),
        ("DELETE", E + S, lambda h, e, s: h.service.remove_story(e, s, h.token(), h.key())),
        ("POST", E + S + "/approve", lambda h, e, s: h.service.approve(e, h.key(), s, h.json().get("approved"))),
        ("POST", E + "/episode", lambda h, e: h.service.make_episode(e, h.key())),
        ("POST", E + "/archive", lambda h, e: h.service.archive(e, h.key())),
    ]

    def key(self):
        return self.headers.get("X-Organizer-Key", "")

    def token(self):
        return self.headers.get("X-Story-Token", "")

    def count(self):
        self.service.limits.visit(self.headers.get("Sprite-Client-Ip") or self.client_address[0])

    def body(self, limit) -> bytes:
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise Problem(411, "no_length") from None
        if not 0 <= size <= limit:
            raise Problem(413, "too_big")
        self.unread = 0
        return self.rfile.read(size)

    def json(self) -> dict:
        try:
            data = json.loads(self.body(MAX_JSON))
        except ValueError:
            raise Problem(400, "bad_json") from None
        if not isinstance(data, dict):
            raise Problem(400, "bad_json")
        return data

    def answer(self):
        path = urlparse(self.path).path
        self.unread = self.headers.get("Content-Length", "0") not in ("", "0")
        try:
            for method, pattern, action in self.ROUTES:
                match = re.fullmatch(pattern, path)
                if match and method == self.command:
                    result = action(self, *match.groups())
                    return self.send(200, json.dumps(result, ensure_ascii=False).encode(), "application/json; charset=utf-8")
            if self.command == "GET":
                return self.page(path)
            raise Problem(404, "not_found")
        except Problem as problem:
            self.send(problem.status, json.dumps({"error": problem.code}).encode(), "application/json; charset=utf-8")
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as error:                    # noqa: BLE001  one bad request must not leak a trace
            print(f"unexpected {type(error).__name__}: {error}", flush=True)
            self.send(500, b'{"error":"server"}', "application/json; charset=utf-8")

    do_GET = do_POST = do_PUT = do_DELETE = answer    # noqa: N815

    def base(self) -> str:
        return (os.environ.get("FMK_PUBLIC_URL") or f"http://{quote(self.headers.get('Host', 'localhost'), safe=':.-')}").rstrip("/")

    def page(self, path):
        media = re.fullmatch(r"/media/([\w-]+)/([\w.-]+)", path)
        if media:
            file = self.service.media(*media.groups())
            return self.file(file, "private, max-age=3600")
        qr = re.fullmatch(r"/qr/([\w-]+)\.svg", path)
        if qr:
            self.service.load(qr[1])
            out = io.BytesIO()
            segno.make(f"{self.base()}/g/{qr[1]}", error="m").save(out, kind="svg", scale=8, border=2,
                                                                        dark="#1d2a4d", light="#ffffff")
            return self.send(200, out.getvalue(), TYPES[".svg"])
        asset = re.fullmatch(r"/static/([\w.-]+)", path)
        if asset and (STATIC / asset[1]).is_file():
            fresh = urlparse(self.path).query != f"v={VERSION}" and not path.endswith(".woff2")
            return self.file(STATIC / asset[1], "no-cache" if fresh else "public, max-age=31536000, immutable")
        app = re.fullmatch(r"/(?:([goan])/([\w-]+))?", path)
        if app:
            fill = {"V": VERSION, "BASE": self.base(), **self.card(*app.groups())}
            page = re.sub(r"%([A-Z]+)%", lambda m: html.escape(fill[m[1]]), (STATIC / "index.html").read_text("utf-8"))
            return self.send(200, page.encode(), TYPES[".html"], {"Cache-Control": "no-cache"})
        raise Problem(404, "not_found")

    def card(self, page, name) -> dict:
        """What WhatsApp, Facebook or X show above a link. They read the page without running it."""
        plain = {"TITLE": "Forget-Me-Knot", "ABOUT": "The podcast your guests make about you.",
                 "PICTURE": f"{self.base()}/static/share.jpg"}
        if page not in ("a", "g", "n"):
            return plain
        try:
            event = self.service.note(name) if page == "n" else self.service.invitation(name)
        except Problem:
            return plain
        about = event["question"] if page == "g" else PHRASES[event["lang"]]["card_album" if page == "a" else "card_note"]
        return {"TITLE": event["title"], "ABOUT": about,
                "PICTURE": f"{self.base()}/static/cover-{event['cover']}.jpg?v={VERSION}"}

    def file(self, path, cache):
        """Safari will not play audio unless the server answers byte ranges."""
        data, kind = path.read_bytes(), TYPES.get(path.suffix, "application/octet-stream")
        wanted = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if wanted and any(wanted.groups()):
            first, last = wanted.groups()
            start = int(first) if first else max(0, len(data) - int(last))
            end = min(int(last), len(data) - 1) if first and last else len(data) - 1
            if start > end:
                return self.send(416, b"", kind, {"Content-Range": f"bytes */{len(data)}"})
            return self.send(206, data[start:end + 1], kind, {"Content-Range": f"bytes {start}-{end}/{len(data)}",
                                                              "Accept-Ranges": "bytes", "Cache-Control": cache})
        self.send(200, data, kind, {"Accept-Ranges": "bytes", "Cache-Control": cache})

    def send(self, status, data, kind, extra=None):
        if getattr(self, "unread", False):
            self.close_connection = True              # a body we refused is still in the socket
        self.send_response(status)
        if status == 200 and len(data) > 1000 and kind.startswith(("text/", "application/", "image/svg")) \
                and "gzip" in self.headers.get("Accept-Encoding", ""):
            data, extra = gzip.compress(data, 6), {**(extra or {}), "Content-Encoding": "gzip", "Vary": "Accept-Encoding"}
            extra.pop("Accept-Ranges", None)
        headers = {"Content-Type": kind, "Content-Length": str(len(data)), "Cache-Control": "no-store",
                   "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                   "X-Frame-Options": "DENY", "X-Robots-Tag": "noindex",
                   "Permissions-Policy": "microphone=(self)",
                   "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; media-src 'self' blob:; "
                                              "object-src 'none'; base-uri 'none'; form-action 'self'",
                   **(extra or {})}
        if self.close_connection:
            headers["Connection"] = "close"
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):                     # links carry private ids: keep them out of the logs
        pass


class Server(ThreadingHTTPServer):
    request_queue_size = 128        # the default, 5, refuses guests when a whole table scans at once


def build(root, host="127.0.0.1", port=8080, service=None) -> ThreadingHTTPServer:
    limits = Limits(daily_minutes=int(os.environ.get("FMK_DAILY_MINUTES", "120")))
    handler = type("BoundHandler", (Handler,), {
        "service": service or Service(root, *connect(), limits,
                                      box_for_all=os.environ.get("FMK_BOX_FOR_ALL") == "1", reader=connect_reader())})
    return Server((host, port), handler)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--data", default=os.environ.get("FMK_DATA", "data"))
    args = parser.parse_args()
    server = build(args.data, args.host, args.port)
    print(f"Forget-Me-Knot on http://{args.host}:{args.port} · speech: {server.RequestHandlerClass.service.speech.name}"
          f" · box: {bool(server.RequestHandlerClass.service.box)}"
          f" · reader: {'gemini' if server.RequestHandlerClass.service.reader else 'rules'}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
