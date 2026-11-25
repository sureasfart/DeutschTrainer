"""Serve the offline trainer on this computer and open its browser interface."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
from threading import Thread
from urllib.parse import parse_qs, urlsplit
import webbrowser

from course import database_path
from web_service import WebService


ASSETS = Path(__file__).resolve().parent / "web"
FILES = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript"),
         "/style.css": ("style.css", "text/css"), "/icon.svg": ("icon.svg", "image/svg+xml")}
PORT = 41763


def backup_db(source, target):
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst)


def web_profile(desktop):
    folder = desktop.parent.with_name("DeutschTrainer-Web")
    target = folder / desktop.name
    if folder.exists():
        return target
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as staging:
        profile = Path(staging) / "profile"
        profile.mkdir()
        if desktop.is_file():
            backup_db(desktop, profile / desktop.name)
            refs = desktop.parent / "reference_pdfs"
            if (refs / "catalog.sqlite3").is_file():
                books = profile / refs.name
                books.mkdir()
                backup_db(refs / "catalog.sqlite3", books / "catalog.sqlite3")
                for pdf in refs.glob("*.pdf"):
                    if re.fullmatch(r"[a-f0-9]{64}\.pdf", pdf.name) and not pdf.is_symlink():
                        shutil.copyfile(pdf, books / pdf.name)
        try:
            profile.rename(folder)
        except OSError:
            if not folder.is_dir():
                raise
    return target


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port, path_factory):
        super().__init__(("127.0.0.1", port), Handler)
        self.origin = f"http://127.0.0.1:{self.server_port}"
        self.worker = ThreadPoolExecutor(max_workers=1)
        try:
            self.app = self.worker.submit(lambda: WebService(path_factory())).result()
        except Exception:
            self.worker.shutdown()
            super().server_close()
            raise

    def run_db(self, fn, *args):
        return self.worker.submit(fn, *args).result()

    def server_close(self):
        super().server_close()
        self.run_db(self.app.store.close)
        self.worker.shutdown()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, content, mime):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(content)

    def as_json(self, value, status=200):
        self.reply(status, json.dumps(value, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def local(self):
        return "http://" + self.headers.get("Host", "") == self.server.origin

    def do_GET(self):
        path = urlsplit(self.path).path
        if not self.local():
            return self.send_error(403)
        if path == "/app-id":
            return self.reply(200, b"DeutschTrainer-Web/1", "text/plain")
        if path in FILES:
            name, mime = FILES[path]
            return self.reply(200, (ASSETS / name).read_bytes(), mime)
        if re.fullmatch(r"/pdf/[0-9a-f]{64}", path):
            pdf = self.server.app.pdfs.folder / (path[5:] + ".pdf")
            if not pdf.is_symlink() and pdf.is_file():
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Length", str(pdf.stat().st_size))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                with pdf.open("rb") as source:
                    shutil.copyfileobj(source, self.wfile)
                return
        self.send_error(404)

    def do_POST(self):
        if (not self.local() or self.headers.get("Origin", self.server.origin) != self.server.origin
                or self.headers.get("X-Trainer") != "web"):
            return self.send_error(403)
        url = urlsplit(self.path)
        try:
            length = int(self.headers["Content-Length"])
            if length < 0:
                raise ValueError("文件长度无效。")
            if url.path == "/upload":
                args = {k: v[0] for k, v in parse_qs(url.query).items()}
                name = args["name"]
                if (name != Path(name).name or not name or name in (".", "..")
                        or any(c in name for c in '\\/:*?"<>|') or Path(name).is_reserved()):
                    raise ValueError("文件名无效。")
                with tempfile.TemporaryDirectory() as temporary:
                    path = Path(temporary) / name
                    with path.open("wb") as output:
                        while length:
                            chunk = self.rfile.read(min(length, 1024 * 1024))
                            if not chunk:
                                raise ValueError("文件传输中断。")
                            output.write(chunk)
                            length -= len(chunk)
                    result = self.server.run_db(self.server.app.upload, args["kind"], args["library"],
                                                args.get("section", ""), path)
            elif url.path == "/api/quit":
                result = {}
                Thread(target=self.server.shutdown, daemon=True).start()
            elif url.path.startswith("/api/"):
                data = json.loads(self.rfile.read(length))
                result = self.server.run_db(self.server.app.dispatch, url.path[5:], data)
            else:
                return self.send_error(404)
            self.as_json(result)
        except (KeyError, TypeError, ValueError, OSError, sqlite3.Error) as exc:
            self.as_json({"error": str(exc) or "操作失败。"}, 400)


def running(port):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        conn.request("GET", "/app-id")
        return conn.getresponse().read(32) == b"DeutschTrainer-Web/1"
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="词间 · 本机 Web 版")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--database", type=Path)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not args.database and running(args.port):
        if not args.no_browser:
            webbrowser.open(f"http://127.0.0.1:{args.port}/")
        return
    with Server(args.port, lambda: args.database or web_profile(database_path())) as server:
        if not args.no_browser:
            webbrowser.open(server.origin)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

