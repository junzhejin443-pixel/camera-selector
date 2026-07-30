"""
Local web server for the industrial camera selector UI.

  python serve_ui.py
  python serve_ui.py --port 8765

Open: http://127.0.0.1:8765/
Serves:
  /           → ui/index.html
  /data/*     → scrapers/storage/clean/*
  /css /js    → ui assets

Phase B5: gzip for compressible assets + sensible Cache-Control.
"""
from __future__ import annotations

import argparse
import gzip
import http.server
import mimetypes
import socketserver
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UI = ROOT / "ui"
CLEAN = ROOT / "scrapers" / "storage" / "clean"

# extensions eligible for on-the-fly gzip
_GZIP_EXT = {".json", ".js", ".css", ".html", ".htm", ".csv", ".svg", ".txt", ".md", ".xml"}


class Handler(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def translate_path(self, path: str) -> str:
        # Map URL paths to filesystem
        raw = path.split("?", 1)[0].split("#", 1)[0]
        if raw in ("/", "/index.html"):
            return str(UI / "index.html")
        if raw in ("/compare.html",):
            return str(UI / "compare.html")
        if raw in ("/brand_sensors.html",):
            return str(UI / "brand_sensors.html")
        if raw.startswith("/css/") or raw.startswith("/js/"):
            return str(UI / raw.lstrip("/"))
        if raw.startswith("/data/"):
            name = raw[len("/data/") :]
            # prevent path escape
            name = name.replace("\\", "/").lstrip("/")
            if ".." in name.split("/"):
                return str(UI / "index.html")
            return str(CLEAN / name)
        # default: only allow ui subtree for safety
        if raw.startswith("/ui/"):
            return str(ROOT / raw.lstrip("/"))
        return str(UI / "index.html")

    def _cache_control(self, fs_path: str) -> str:
        p = Path(fs_path)
        # catalog JSON changes when rebuilt — short cache + revalidate
        if p.suffix.lower() == ".json" or "/storage/clean" in str(p).replace("\\", "/"):
            return "public, max-age=120, must-revalidate"
        # static UI assets
        if p.suffix.lower() in {".js", ".css", ".html", ".htm", ".svg", ".ico"}:
            return "public, max-age=3600, must-revalidate"
        return "public, max-age=300"

    def _content_type(self, fs_path: str) -> str:
        ctype, _ = mimetypes.guess_type(fs_path)
        if ctype:
            if ctype.startswith("text/") or ctype in (
                "application/javascript",
                "application/json",
                "image/svg+xml",
            ):
                if "charset" not in ctype:
                    ctype = f"{ctype}; charset=utf-8"
            return ctype
        if fs_path.endswith(".json"):
            return "application/json; charset=utf-8"
        if fs_path.endswith(".js"):
            return "application/javascript; charset=utf-8"
        if fs_path.endswith(".css"):
            return "text/css; charset=utf-8"
        return "application/octet-stream"

    def do_GET(self) -> None:
        fs_path = self.translate_path(self.path)
        path = Path(fs_path)
        if not path.is_file():
            self.send_error(404, "File not found")
            return

        data = path.read_bytes()
        ctype = self._content_type(str(path))
        accept = (self.headers.get("Accept-Encoding") or "").lower()
        use_gzip = (
            "gzip" in accept
            and path.suffix.lower() in _GZIP_EXT
            and len(data) >= 512
        )

        if use_gzip:
            payload = gzip.compress(data, compresslevel=6)
            encoding = "gzip"
        else:
            payload = data
            encoding = None

        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        if encoding:
            self.send_header("Content-Encoding", encoding)
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Cache-Control", self._cache_control(str(path)))
        self.send_header("Access-Control-Allow-Origin", "*")
        # help clients see savings
        if use_gzip:
            self.send_header("X-Uncompressed-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_HEAD(self) -> None:
        fs_path = self.translate_path(self.path)
        path = Path(fs_path)
        if not path.is_file():
            self.send_error(404, "File not found")
            return
        data = path.read_bytes()
        ctype = self._content_type(str(path))
        accept = (self.headers.get("Accept-Encoding") or "").lower()
        use_gzip = (
            "gzip" in accept
            and path.suffix.lower() in _GZIP_EXT
            and len(data) >= 512
        )
        length = len(gzip.compress(data, compresslevel=6)) if use_gzip else len(data)
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Cache-Control", self._cache_control(str(path)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main() -> None:
    ap = argparse.ArgumentParser(description="Serve camera selector UI")
    ap.add_argument("--port", type=int, default=8877)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    data = CLEAN / "ALL_cameras_list.json"
    if not data.exists():
        print(f"[error] missing {data}")
        print("Run first: python -m scrapers.lib.build_master_catalog")
        sys.exit(1)
    if not (UI / "index.html").exists():
        print(f"[error] missing UI at {UI}")
        sys.exit(1)

    # Find free port if default busy
    port = args.port
    for _try in range(20):
        try:
            test = socketserver.TCPServer((args.host, port), Handler)
            test.server_close()
            break
        except OSError:
            port += 1
    else:
        print("[error] no free port near", args.port)
        sys.exit(1)

    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer((args.host, port), Handler) as httpd:
        url = f"http://{args.host}:{port}/"
        raw_kb = data.stat().st_size // 1024
        print(f"[ui] serving {url}")
        print(f"[ui] data  {data} ({raw_kb} KB raw; gzip on Accept-Encoding)")
        print("[ui] cache: JSON max-age=120; static max-age=3600")
        if port != args.port:
            print(f"[ui] note: port {args.port} busy, using {port}")
        print("[ui] Ctrl+C to stop")
        if not args.no_browser:
            try:
                import webbrowser

                webbrowser.open(url)
            except Exception:
                pass
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n[ui] stopped")


if __name__ == "__main__":
    main()
