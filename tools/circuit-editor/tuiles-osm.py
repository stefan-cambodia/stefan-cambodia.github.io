#!/usr/bin/env python3
"""The OpenStreetMap map images for the editor installed on the computer.

The installed editor is a page read from the disk (file://): Chrome sends no
Referer with its requests, and tile.openstreetmap.org answers each image with
« 403 Access blocked » (its tile usage policy, https://osm.wiki/Blocked). This
relay, started by editeur-circuits.sh, fetches the images under the editor's own
name (an honest User-Agent, as the policy asks of an application), keeps them on
the computer (~/.cache/editeur-circuits/tiles, seven days fresh) and hands them
to the page at http://127.0.0.1:47815/osm/{z}/{x}/{y}.png. It listens only on
127.0.0.1, fetches at most two images at a time, and stops by itself after
twelve hours without a request. Python's standard library only.

    tuiles-osm.py [--port N] [--cache DIR]
"""
import argparse
import hashlib
import http.client
import os
import pathlib
import queue
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 47815
HOST = "tile.openstreetmap.org"
AGENT = "editeur-circuits/1.0 (3D Buggy circuit editor, desktop; +https://stefan-cambodia.github.io/tools/circuit-editor/)"
FRESH_S = 7 * 24 * 3600
IDLE_S = 12 * 3600
CACHE_MAX = 400 * 1024 * 1024
PATH = re.compile(r"^/osm/(\d{1,2})/(\d{1,7})/(\d{1,7})\.png$")
# The image the tile servers send instead of the map when they refuse (« Access blocked »):
# never kept, so that a refusal does not stay on the computer for a week.
BLOCKED_MD5 = {"8e8d1ff492c2bdae445a83ccdb8e449f"}


class Upstream:
    """Two kept-alive connections to the tile server: at most two images at a time."""

    def __init__(self, n=2):
        self.pool = queue.Queue()
        for _ in range(n):
            self.pool.put(None)

    def get(self, path):
        conn = self.pool.get()
        try:
            for attempt in (0, 1):
                if conn is None:
                    conn = http.client.HTTPSConnection(HOST, timeout=20)
                try:
                    conn.request("GET", path, headers={"User-Agent": AGENT, "Accept": "image/png"})
                    r = conn.getresponse()
                    return r.status, r.read()
                except (OSError, http.client.HTTPException):
                    conn.close()
                    conn = None
                    if attempt:
                        raise
        finally:
            self.pool.put(conn)


def prune(root):
    """Keeps the cache under CACHE_MAX, the oldest images going first."""
    files = []
    total = 0
    for p in root.rglob("*.png"):
        try:
            st = p.stat()
        except OSError:
            continue
        files.append((st.st_mtime, st.st_size, p))
        total += st.st_size
    files.sort()
    for _, size, p in files:
        if total <= CACHE_MAX * 0.8:
            break
        try:
            p.unlink()
            total -= size
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--cache", default=os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "editeur-circuits", "tiles"))
    args = ap.parse_args()
    root = pathlib.Path(args.cache)
    root.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=prune, args=(root,), daemon=True).start()
    up = Upstream()
    last = [time.monotonic()]

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def send(self, status, body, ctype="image/png", age=None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            if age is not None:
                self.send_header("Cache-Control", "max-age=%d" % age)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            last[0] = time.monotonic()
            if self.path == "/ping":
                self.send(200, b"editeur-circuits tuiles-osm\n", "text/plain")
                return
            m = PATH.match(self.path.split("?", 1)[0])
            if not m:
                self.send(404, b"", "text/plain")
                return
            z, x, y = (int(v) for v in m.groups())
            if z > 19 or x >= 2 ** z or y >= 2 ** z:
                self.send(404, b"", "text/plain")
                return
            f = root / str(z) / str(x) / ("%d.png" % y)
            kept = None
            try:
                st = f.stat()
                kept = f.read_bytes()
                if time.time() - st.st_mtime < FRESH_S:
                    self.send(200, kept, age=86400)
                    return
            except OSError:
                pass
            try:
                status, body = up.get("/%d/%d/%d.png" % (z, x, y))
            except (OSError, http.client.HTTPException):
                status, body = 0, b""
            if status == 200 and body[:8] == b"\x89PNG\r\n\x1a\n":
                if hashlib.md5(body).hexdigest() in BLOCKED_MD5:
                    if kept:
                        self.send(200, kept, age=3600)
                    else:
                        self.send(502, b"", "text/plain")
                    return
                try:
                    f.parent.mkdir(parents=True, exist_ok=True)
                    tmp = f.with_suffix(".tmp%d" % threading.get_ident())
                    tmp.write_bytes(body)
                    os.replace(tmp, f)
                except OSError:
                    pass
                self.send(200, body, age=86400)
            elif kept:
                self.send(200, kept, age=3600)
            else:
                self.send(502 if status in (0, 200) else status, b"", "text/plain")

    try:
        srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as e:
        print("tuiles-osm : le port %d est pris (%s)" % (args.port, e), file=sys.stderr)
        return 1
    srv.daemon_threads = True

    def watch():
        while time.monotonic() - last[0] < IDLE_S:
            time.sleep(60)
        srv.shutdown()

    threading.Thread(target=watch, daemon=True).start()
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
