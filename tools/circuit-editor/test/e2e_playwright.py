#!/usr/bin/env python3
"""End-to-end test of the circuit editor in a real browser, network mocked.

    python3 tools/circuit-editor/test/e2e_playwright.py [--browser webkit|chrome|chromium]
                                                         [--screenshots DIR] [--headed]

Needs the Python "playwright" module and one browser it can launch. WebKit is
tried first, then the Chrome installed on the machine, then Playwright's own
Chromium; the script says which one ran and why the others did not.

What is real: the page, served from this checkout by a local web server, and
Leaflet, loaded from cdnjs with its SRI hash (so the hash is checked by a
browser). What is mocked: map tiles, Overpass (the recorded Angkor answer),
Open-Meteo, Nominatim and the GitHub API. Any other request fails the test.

It loads the roads, places four waypoints, checks undo and redo, downloads the
file and validates it (hash recomputed here in Python, schema and rules by
test/validate.mjs when Node is there), sends it to the mocked GitHub API with a
conflict on the catalogue, reopens the file (with the roads kept on the computer,
then without), leaves a drawing and takes it up again on a new visit, then
keeps two circuits in « Mes circuits » and goes from one to the other, imports
photos that carry a GPS position (accepted near the course, refused elsewhere), and
checks what the page says when Open-Meteo has given
its 600 altitudes of the minute and when every Overpass server is down. The editor is meant for a desktop browser: the
test runs at 1280 x 800.
"""

import argparse
import os
import base64
import functools
import hashlib
import http.server
import json
import math
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]                      # the site's checkout
PAGE = "/tools/circuit-editor/index.html"
FIXTURE = HERE / "fixtures" / "angkor-wat.overpass.json"
# Four points of the sample loop (see helpers.mjs), on roads of the fixture.
WAYPOINTS = [(13.41384, 103.856094), (13.416375, 103.851813), (13.416303, 103.847743), (13.414028, 103.85076)]
# Where photo-near.jpg and photo-near-2.jpg were "taken" (helpers.mjs, PHOTO_FIXTURES).
PHOTO_FIXTURE_PLACES = [(13.416314, 103.853748), (13.413798, 103.853645)]
FAKE_TOKEN = "e2e-token-not-a-real-one"
PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
CORS = {"access-control-allow-origin": "*", "access-control-expose-headers": "retry-after"}

checks = []


def check(ok, what):
    checks.append((bool(ok), what))
    print(("  ok   " if ok else "  FAIL ") + what)
    return ok


def q2(v):
    return math.floor(v * 100 + 0.5)


def canonical_text(t):
    """The canonical form of FORMAT.md, a third time (the core and helpers.mjs hold the others)."""
    lines = [
        "cambotrack/1", "kind=%s" % t["kind"], "laps=%d" % t.get("laps", 1),
        "scale=%d" % math.floor(t["scale"] * 1000 + 0.5),
        "vertical_scale=%d" % math.floor(t["vertical_scale"] * 1000 + 0.5),
        "road_width=%d" % q2(t["road_width"]), "spacing=%d" % q2(t["spacing"]),
        "surfaces=" + ",".join(t["surfaces"]), "points=%d" % len(t["points"]),
        ";".join("%d,%d,%d,%d,%d,%d" % (q2(p[0]), q2(p[1]), q2(p[2]), q2(p[3]), p[4], p[5]) for p in t["points"]),
        "checkpoints=" + ",".join(str(i) for i in t["checkpoints"]),
        "gates=" + ",".join(str(i) for i in t.get("gates", [])),
    ]
    return "".join(line + "\n" for line in lines)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve():
    handler = functools.partial(Quiet, directory=str(ROOT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def overpass_area_km2(query):
    """The area of an Overpass query's bounding box (south, west, north, east)."""
    m = re.search(r"\(([-0-9.]+),([-0-9.]+),([-0-9.]+),([-0-9.]+)\)", query)
    if not m:
        return 0.0
    s, w, n, e = (float(v) for v in m.groups())
    return (n - s) * 111.32 * (e - w) * 111.32 * math.cos(math.radians((s + n) / 2))


class Network:
    """Answers every request the page makes outside this machine."""

    def __init__(self):
        self.overpass_body = FIXTURE.read_bytes()
        self.overpass_calls = []          # (host, query)
        self.overpass_down = set()        # hosts that answer 504
        self.overpass_max_km2 = None      # every host answers 504 for a larger box (a busy server timing out)
        self.elevation_calls = []         # coordinates per request
        self.elevation_429 = 0            # how many times to answer 429 first
        self.elevation_retry_after = "1"  # seconds, as the minute's allowance gives them
        self.nominatim_calls = []
        self.github_files = {}            # path -> (sha, bytes)
        self.github_log = []              # (method, path, authorization, body)
        self.github_conflict_once = True  # the catalogue changes under the first write
        self.unexpected = []
        self.libheif_calls = 0
        self.overture = {name: (HERE / "fixtures" / ("overture-%s.pmtiles" % name)).read_bytes() for name in ("buildings", "base")}
        self.overture_calls = []          # (archive, first byte, length)
        self.overture_down = False
        self.shared_recipes = None        # tracks/objects.json of the site (bytes), or None: not there
        self.recipes_reads = 0
        self.recipes_down = False         # the site cannot be reached
        self.snap_body = None             # what Overpass answers to « what stands here? » (a monument's place), bytes
        self.snap_calls = []              # those questions' text
        self.snap_down = False            # no server answers them

    def handle(self, route, request):
        url = urllib.parse.urlparse(request.url)
        host = url.hostname or ""
        if host in ("127.0.0.1", "localhost"):
            return route.continue_()
        if host == "cdnjs.cloudflare.com" and "/ajax/libs/leaflet/1.9.4/" in url.path:
            return route.continue_()      # the real file: the browser checks its SRI hash
        if host == "cdn.jsdelivr.net" and url.path == "/npm/libheif-js@1.23.5/libheif-wasm/libheif-bundle.js":
            self.libheif_calls += 1
            return route.continue_()      # the real HEIC decoder, SRI checked too
        if host.endswith("tile.openstreetmap.org") or host.endswith("arcgisonline.com") or host.endswith("opentopomap.org"):
            return route.fulfill(status=200, content_type="image/png", body=PNG_1X1, headers=CORS)
        if host == "fonts.googleapis.com" and url.path == "/css2" and "Noto+Sans+Khmer" in request.url:
            self.font_calls = getattr(self, "font_calls", 0) + 1
            return route.fulfill(status=200, content_type="text/css", body="/* Noto Sans Khmer */", headers=CORS)
        if host == "tiles.overturemaps.org":
            return self.overture_tiles(route, request, url)
        if url.path.endswith("/api/interpreter"):
            return self.overpass(route, request, host)
        if host == "api.open-meteo.com":
            return self.elevation(route, url)
        if host == "nominatim.openstreetmap.org" and url.path == "/reverse":
            # What lies at a point: a name made from the latitude, to tell the two ends apart.
            q = dict(urllib.parse.parse_qsl(url.query))
            self.reverse_calls = getattr(self, "reverse_calls", 0) + 1
            body = {"name": "", "address": {"village": "Lieu %s" % q.get("lat", "?")[:7], "country": "Cambodge"}}
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(body), headers=CORS)
        if host == "nominatim.openstreetmap.org":
            self.nominatim_calls.append(url.query)
            body = [{"display_name": "Angkor Vat, Siem Reap, Cambodge", "lat": "13.4125", "lon": "103.8666",
                     "boundingbox": ["13.4084", "13.4166", "103.8614", "103.8717"]},
                    {"display_name": "Angkor Thom, Siem Reap, Cambodge", "lat": "13.4412", "lon": "103.8590",
                     "boundingbox": ["13.4270", "13.4550", "103.8440", "103.8740"]}]
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(body), headers=CORS)
        if host == "api.github.com":
            return self.github(route, request, url)
        if host == "stefan-cambodia.github.io" and url.path == "/tracks/objects.json":
            # The shared library of recipes, as the site serves it (none until one is shared).
            self.recipes_reads += 1
            if self.recipes_down:
                return route.abort()
            if self.shared_recipes is None:
                return route.fulfill(status=404, content_type="text/plain", body="Not Found", headers=CORS)
            return route.fulfill(status=200, content_type="application/json", body=self.shared_recipes, headers=CORS)
        self.unexpected.append(request.url)
        return route.abort()

    def overture_tiles(self, route, request, url):
        m = re.match(r"^/[0-9.-]+/(buildings|base)\.pmtiles$", url.path)
        rng = re.match(r"bytes=(\d+)-(\d+)$", request.headers.get("range", ""))
        if self.overture_down:
            return route.fulfill(status=503, body="down", headers=CORS)
        if not m or not rng:
            self.unexpected.append(request.url)
            return route.fulfill(status=400, body="bad", headers=CORS)
        data, a, b = self.overture[m.group(1)], int(rng.group(1)), int(rng.group(2))
        self.overture_calls.append((m.group(1), a, b - a + 1))
        headers = dict(CORS, **{"content-range": "bytes %d-%d/%d" % (a, min(b, len(data) - 1), len(data)),
                                "access-control-expose-headers": "content-range"})
        return route.fulfill(status=206, content_type="application/octet-stream", body=data[a:b + 1], headers=headers)

    def overpass(self, route, request, host):
        query = urllib.parse.parse_qs(request.post_data or "").get("data", [""])[0]
        if "out tags geom;" in query:
            # What stands round a monument (the Factory's question, word for word).
            self.snap_calls.append(query)
            if self.snap_down or self.snap_body is None:
                return route.fulfill(status=504, content_type="text/html", body="<h1>504 Gateway Time-out</h1>", headers=CORS)
            return route.fulfill(status=200, content_type="application/json", body=self.snap_body, headers=CORS)
        self.overpass_calls.append((host, query))
        if host in self.overpass_down or (self.overpass_max_km2 and overpass_area_km2(query) > self.overpass_max_km2):
            return route.fulfill(status=504, content_type="text/html", body="<h1>504 Gateway Time-out</h1>", headers=CORS)
        return route.fulfill(status=200, content_type="application/json", body=self.overpass_body, headers=CORS)

    def elevation(self, route, url):
        q = urllib.parse.parse_qs(url.query)
        lats = [float(v) for v in q["latitude"][0].split(",")]
        lons = [float(v) for v in q["longitude"][0].split(",")]
        self.elevation_calls.append(len(lats))
        if self.elevation_429 > 0:
            self.elevation_429 -= 1
            headers = dict(CORS)
            headers["retry-after"] = self.elevation_retry_after
            return route.fulfill(status=429, content_type="application/json",
                                 body='{"error":true,"reason":"Too many requests"}', headers=headers)
        # A gentle hill, in whole metres like the real answers.
        ele = [float(round(24 + 9 * math.sin(la * 1500) + 7 * math.cos(lo * 1100))) for la, lo in zip(lats, lons)]
        return route.fulfill(status=200, content_type="application/json", body=json.dumps({"elevation": ele}), headers=CORS)

    def github(self, route, request, url):
        headers = dict(CORS)
        headers["access-control-allow-headers"] = "authorization, content-type, x-github-api-version, accept"
        headers["access-control-allow-methods"] = "GET, PUT, DELETE, OPTIONS"
        if request.method == "OPTIONS":
            return route.fulfill(status=204, headers=headers)
        path = urllib.parse.unquote(url.path).split("/contents/", 1)[-1]
        self.github_log.append((request.method, url.path, url.query, request.headers.get("authorization"), request.post_data))

        def reply(status, body):
            return route.fulfill(status=status, content_type="application/json", body=json.dumps(body), headers=headers)

        if request.headers.get("authorization") != "Bearer " + FAKE_TOKEN:
            return reply(401, {"message": "Bad credentials"})
        if request.method == "GET":
            if path not in self.github_files:
                return reply(404, {"message": "Not Found"})
            sha, data = self.github_files[path]
            return reply(200, {"type": "file", "path": path, "sha": sha, "size": len(data), "encoding": "base64",
                               "content": base64.encodebytes(data).decode()})
        if request.method == "PUT":
            body = json.loads(request.post_data)
            data = base64.b64decode(body["content"])
            existing = self.github_files.get(path)
            if path.endswith("index.json") and self.github_conflict_once:
                # Someone else publishes at the same moment: the file is not what the page read.
                self.github_conflict_once = False
                other = b'{"format": "cambotrack-catalog", "version": 1, "updated": "2026-11-26T13:00:00Z", "tracks": [\n' \
                        b'  {"id": "someone-else", "name": "Autre", "file": "someone-else.cambotrack.json", "hash": "' + b"a" * 64 + \
                        b'", "kind": "stage", "laps": 1, "length_game_m": 2000, "climb_m": 0, "games": ["3d_buggy"], ' \
                        b'"author": "", "updated": "2026-11-26T13:00:00Z"}\n]}\n'
                self.github_files[path] = (hashlib.sha1(other).hexdigest(), other)
                return reply(409, {"message": "%s does not match" % path})
            if existing and body.get("sha") != existing[0]:
                return reply(409 if body.get("sha") else 422, {"message": "sha mismatch"})
            if not existing and body.get("sha"):
                return reply(422, {"message": "sha given for a new file"})
            if body.get("branch") != "main":
                return reply(422, {"message": "wrong branch"})
            sha = hashlib.sha1(data).hexdigest()
            self.github_files[path] = (sha, data)
            return reply(200 if existing else 201, {"content": {"path": path, "sha": sha},
                                                    "commit": {"sha": "c0ffee", "html_url": "https://github.com/example/commit/c0ffee"}})
        if request.method == "DELETE":
            body = json.loads(request.post_data)
            existing = self.github_files.get(path)
            if not existing:
                return reply(404, {"message": "Not Found"})
            if body.get("sha") != existing[0] or body.get("branch") != "main":
                return reply(409, {"message": "sha mismatch"})
            del self.github_files[path]
            return reply(200, {"content": None, "commit": {"sha": "dead", "html_url": "https://github.com/example/commit/dead"}})
        return reply(405, {"message": "method"})


def launch(p, wanted):
    """Returns (browser, name). Tries the browsers in order and reports the failures."""
    order = [wanted] if wanted else ["webkit", "chrome", "chromium"]
    for name in order:
        try:
            if name == "webkit":
                return p.webkit.launch(), name
            if name == "chrome":
                return p.chromium.launch(channel="chrome"), name
            return p.chromium.launch(), name
        except Exception as err:            # noqa: BLE001 - whatever stops a launch, try the next
            lines = [line.strip("║ \\").strip() for line in str(err).strip().splitlines()]
            reason = " ".join(line for line in lines[:14] if line.strip("╔╗╚╝═ ") and "Playwright Team" not in line)
            print("  note: %s cannot run here: %s" % (name, reason[:400]))
    raise SystemExit("No browser could be launched: the end-to-end test did not run.")


def click_latlon(page, lat, lon):
    x, y = page.evaluate(
        """([lat, lon]) => {
            const p = window.circuitEditor.map.latLngToContainerPoint([lat, lon]);
            const r = document.getElementById('map').getBoundingClientRect();
            return [r.left + p.x, r.top + p.y];
        }""", [lat, lon])
    page.mouse.click(x, y)


def new_page(context, errors, base, width, height, keep_offer=False):
    """A page of its own. The drawing an earlier page left is declined, unless keep_offer."""
    page = context.new_page()
    page.set_viewport_size({"width": width, "height": height})
    page.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.goto(base + PAGE)
    page.wait_for_function("window.circuitEditor && window.circuitEditor.map")
    if not keep_offer and page.locator("#draft").is_visible():
        page.click("#draft-ignore")
    return page


def forget_roads(page):
    """The roads kept by earlier pages are forgotten, with the page's own button (Tracé tab)."""
    page.click("#tabbtn-trace")
    page.wait_for_selector("#roads-kept:not([hidden])")
    page.click("#roads-forget")
    page.wait_for_selector("#roads-kept", state="hidden")


def forget_elevations(page):
    """The altitudes kept by earlier pages are forgotten (no button: straight in the database)."""
    page.evaluate("""() => new Promise((done) => { const q = indexedDB.open('circuit-editor');
        q.onsuccess = () => { const tx = q.result.transaction(['elevations'], 'readwrite');
            tx.objectStore('elevations').clear(); tx.oncomplete = () => { q.result.close(); done(); }; }; })""")


def shot(page, folder, name):
    if folder:
        pathlib.Path(folder).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(pathlib.Path(folder) / name))


def desktop_run(context, net, errors, base, shots, tmp):
    print("Desktop, 1280 x 800")
    page = new_page(context, errors, base, 1280, 800)
    check(page.evaluate("typeof L === 'object' && L.version") == "1.9.4", "Leaflet 1.9.4 loaded from cdnjs (the SRI hash matched)")
    check(page.locator("html").get_attribute("lang") == "fr", "the page is in French")
    check(page.locator("#download").is_disabled() and page.locator("#send").is_disabled(), "nothing to export before a course exists")

    # A click before any road is loaded (beside the first steps' card): a hint, no waypoint.
    check(page.locator("#welcome").is_visible(), "the first steps are on the map of an empty page")
    page.mouse.click(60, 300)
    page.wait_for_selector("#toast:not([hidden])")
    check("Chargez d'abord les routes" in page.inner_text("#toast").replace(" ", " "), "hint when no road is loaded")

    # Too wide a view is refused.
    page.evaluate("window.circuitEditor.map.setView([13.41, 103.86], 9, { animate: false })")
    page.wait_for_function("document.getElementById('load-roads').textContent.includes('Zoomez')")
    page.click("#load-roads")
    page.wait_for_function("document.getElementById('toast').textContent.includes('Zone trop grande')")
    check(len(net.overpass_calls) == 0, "over 1 500 km²: refused, no request sent")

    # The search runs on Enter only.
    page.fill("#search-input", "Angkor")
    page.wait_for_timeout(400)
    check(len(net.nominatim_calls) == 0, "search: nothing is asked while typing")
    page.press("#search-input", "Enter")
    page.wait_for_selector("#search-results button")
    check(len(net.nominatim_calls) == 1 and "q=Angkor" in net.nominatim_calls[0], "search: one request on Enter")
    page.click("#search-results button >> nth=0")
    page.wait_for_function("window.circuitEditor.map.getZoom() >= 14")
    check(page.locator("#search-results").is_hidden(), "search: choosing a result moves the map and closes the list")

    # Frame the four waypoints, then load the roads: the first server is down, the mirror answers.
    page.evaluate(
        """(pts) => window.circuitEditor.map.fitBounds(pts, { padding: [170, 170], animate: false })""",
        [list(w) for w in WAYPOINTS])
    page.wait_for_function("document.getElementById('load-roads').textContent.includes('Charger')")
    net.overpass_down = {"overpass-api.de"}
    page.click("#load-roads")
    page.wait_for_function("window.circuitEditor.graph.ways.length > 0", timeout=20000)
    page.wait_for_function("document.getElementById('toast').textContent.includes('routes ajoutées')")
    hosts = [h for h, _ in net.overpass_calls]
    check(hosts[:2] == ["overpass-api.de", "maps.mail.ru"], "Overpass: a 504 on the main server, the mirror is asked next (%s)" % hosts)
    query = net.overpass_calls[-1][1]
    check(query.startswith("[out:json][timeout:60];way[highway](") and query.endswith(");out body qt;>;out skel qt;"),
          "Overpass query: way[highway] on the view, then its nodes")
    ways = page.evaluate("window.circuitEditor.graph.ways.length")
    check(ways == 229, "roads loaded without footways, steps or pedestrian ways (%d ways)" % ways)
    # Loading the same view again adds nothing, and starts with the server that worked.
    page.click("#load-roads")
    page.wait_for_function("document.getElementById('toast').textContent.includes('Aucune nouvelle route')")
    check(net.overpass_calls[-1][0] == "maps.mail.ru" and page.evaluate("window.circuitEditor.graph.ways.length") == ways,
          "a second load merges by OSM id and adds nothing")
    # Every server gives up on the whole view (504), but answers for a quarter of it:
    # the editor loads the four quarters, starting with the server that answered last.
    view = overpass_area_km2(net.overpass_calls[-1][1])
    net.overpass_max_km2 = view / 3
    calls = len(net.overpass_calls)
    page.evaluate("""() => { window.__toasts = []; new MutationObserver(() => window.__toasts.push(document.getElementById('toast').textContent))
      .observe(document.getElementById('toast'), { childList: true, subtree: true, characterData: true }); }""")
    page.click("#load-roads")
    for _ in range(100):
        if len(net.overpass_calls) - calls >= 7:
            break
        page.wait_for_timeout(200)
    page.wait_for_function("!document.getElementById('load-roads').disabled", timeout=20000)
    check(any("quatre morceaux" in t for t in page.evaluate("window.__toasts")), "the split is announced (%.1f km² view)" % view)
    asked = net.overpass_calls[calls:]
    sizes = [overpass_area_km2(q) for _, q in asked]
    check(len(asked) == 7 and all(a > view / 3 for a in sizes[:3]) and all(a < view / 3 for a in sizes[3:])
          and abs(sum(sizes[3:]) - view) < view * 0.02 and all(h == "maps.mail.ru" for h, _ in asked[3:]),
          "a view every server fails on is loaded in four quarters (%s)" % ["%s %.2f" % (h, a) for (h, _), a in zip(asked, sizes)])
    check(page.evaluate("localStorage.getItem('circuit-editor.overpass')") == "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
          "the server that answered is remembered for the next visit")
    net.overpass_max_km2 = None

    # Four waypoints.
    for lat, lon in WAYPOINTS:
        click_latlon(page, lat, lon)
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 4")
    check(page.locator(".wp").count() == 4, "four waypoints placed by clicking on roads")
    state = page.evaluate("""() => { const c = window.circuitEditor.current;
        return { ok: c.route.ok, legs: c.route.legs.length, len: c.result && c.result.stats.length_game_m }; }""")
    check(state["ok"] and state["legs"] == 4 and state["len"] > 400, "the loop is routed: 4 legs, %.0f m of game" % (state["len"] or 0))
    check("Boucle" in page.inner_text("#summary"), "the panel head sums the course up: %s" % page.inner_text("#summary").replace(" ", " "))

    # A click away from any road: a hint, still four waypoints.
    click_latlon(page, 13.4188, 103.8492)
    page.wait_for_function("document.getElementById('toast').textContent.includes('Pas de route')")
    check(page.locator(".wp").count() == 4, "a click away from the roads adds nothing and says why")

    # Undo, redo, with the keyboard.
    page.keyboard.press("Control+z")
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 3")
    page.keyboard.press("Control+y")
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 4")
    check(True, "Ctrl+Z and Ctrl+Y undo and redo")

    # Tool « Modifier »: a click on the course inserts a waypoint; right click deletes it.
    mid = page.evaluate("""() => { const l = window.circuitEditor.current.route.legs[1], k = Math.floor(l.lat.length / 2);
        return [l.lat[k], l.lon[k]]; }""")
    page.click("#tool-edit")
    click_latlon(page, mid[0], mid[1])
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 5")
    check(page.evaluate("window.circuitEditor.state.waypoints[2].lat") - mid[0] < 1e-4, "« Modifier »: a click on the course inserts a waypoint in that leg")
    page.locator(".wp").nth(2).click(button="right")
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 4")
    check(True, "a right click on a waypoint deletes it")
    page.click("#tool-add")

    # Dragging a waypoint snaps it again.
    before = page.evaluate("window.circuitEditor.state.waypoints[1]")
    box = page.locator(".wp").nth(1).bounding_box()
    page.mouse.move(box["x"] + 15, box["y"] + 15)
    page.mouse.down()
    page.mouse.move(box["x"] + 45, box["y"] + 22, steps=6)
    page.mouse.up()
    page.wait_for_function("(lat) => window.circuitEditor.state.waypoints[1].lat !== lat", arg=before["lat"])
    after = page.evaluate("window.circuitEditor.state.waypoints[1]")
    check(after["edge"] >= 0 and page.evaluate("window.circuitEditor.current.route.ok"), "a dragged waypoint snaps to a road and the course is recomputed")
    page.keyboard.press("Control+z")
    page.wait_for_function("(lat) => window.circuitEditor.state.waypoints[1].lat === lat", arg=before["lat"])

    # Reverse keeps the start of a loop.
    first = page.evaluate("window.circuitEditor.state.waypoints.map(w => w.lat)")
    page.click("#reverse")
    rev = page.evaluate("window.circuitEditor.state.waypoints.map(w => w.lat)")
    check(rev == [first[0]] + first[:0:-1], "« Inverser » turns the loop the other way round from the same start")
    page.click("#reverse")

    # Relief: fetched in the background, at most 100 coordinates a request, with a 429 on the way.
    net.elevation_429 = 1
    page.click("#tabbtn-relief")
    page.wait_for_function("document.getElementById('relief-status').textContent.includes('Relief chargé')", timeout=30000)
    check(net.elevation_calls and max(net.elevation_calls) <= 100, "Open-Meteo: %s coordinates per request, 100 at most" % net.elevation_calls)
    check("m" in page.inner_text("#rl-climb"), "relief: positive climb shown (%s)" % page.inner_text("#rl-climb").replace(" ", " "))
    check("surface" in page.inner_text("#tab-relief"), "relief: the page says it is a surface model")
    # The profile points at the map: the spot under the pointer, and a click takes the map there.
    box = page.locator("#profile").bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)
    page.wait_for_function("window.circuitEditor.probe.index >= 0")
    spot = page.evaluate("""() => { const e = window.circuitEditor, i = e.probe.index, pr = e.current.result.profile, ll = e.probe.ll[i];
        let near = Infinity; const line = e.current.route.line;
        for (let k = 0; k < line.lat.length; k++) near = Math.min(near, window.CircuitCore.distance(ll[0], ll[1], line.lat[k], line.lon[k]));
        return { share: pr.dist[i] / pr.dist[pr.dist.length - 1], near: near, shown: !!document.querySelector('.leaflet-probe-pane path[fill="#e8590c"]'), ll: ll }; }""")
    check(abs(spot["share"] - 0.5) < 0.02 and spot["near"] < 40 and spot["shown"],
          "hovering the middle of the profile shows that spot on the map: %.0f %% of the course, %.0f m from the routed line" % (100 * spot["share"], spot["near"]))
    page.mouse.click(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)
    page.wait_for_function("(ll) => { const c = window.circuitEditor.map.getCenter(); return Math.abs(c.lat - ll[0]) < 1e-4 && Math.abs(c.lng - ll[1]) < 1e-4; }", arg=spot["ll"])
    check(True, "a click on the profile brings the map to that spot")
    page.mouse.move(box["x"] - 30, box["y"] - 30)
    page.wait_for_function("window.circuitEditor.probe.index === -1")
    check(True, "the spot goes when the pointer leaves the profile")
    # « Lissage du relief »: the course is computed again, and the choice travels in the file.
    climb = page.evaluate("window.circuitEditor.current.result.track.elevation.climb_m")
    page.select_option("#f-rsmooth", "300")
    page.wait_for_function("window.circuitEditor.current.settings.relief_smooth_m === 300 && window.circuitEditor.current.result.ok")
    strong = page.evaluate("(() => { const t = window.circuitEditor.current.result.track; return [t.elevation.climb_m, t.editor.relief_smooth_m]; })()")
    check(strong[1] == 300 and strong[0] <= climb, "« Lissage du relief » on « Fort »: %s m of climb instead of %s, kept in the file" % (strong[0], climb))
    shot(page, shots, "desktop-relief.png")

    objects_run(page, shots)
    spots_run(page, shots)
    stretches_run(page, shots)

    # Settings, then download.
    page.click("#tabbtn-settings")
    page.fill("#f-name", "Essai de bout en bout")
    check(page.input_value("#f-id") == "essai-de-bout-en-bout", "the identifier follows the name")
    page.fill("#f-author", "e2e")
    page.click("#tabbtn-send")
    with page.expect_download() as info:
        page.click("#download")
    download = info.value
    target = pathlib.Path(tmp) / download.suggested_filename
    download.save_as(str(target))
    check(download.suggested_filename == "essai-de-bout-en-bout.cambotrack.json", "download: %s" % download.suggested_filename)
    text = target.read_text(encoding="utf-8")
    track = json.loads(text)
    check(track["format"] == "cambotrack" and track["version"] == 1 and track["kind"] == "loop" and track["laps"] == 3,
          "the file is a cambotrack loop, version 1, 3 laps")
    check(track["points"][0][:3] == [0, 0, 0] and len(track["points"]) >= 8, "%d points, the first at the origin" % len(track["points"]))
    check(hashlib.sha256(canonical_text(track).encode("utf-8")).hexdigest() == track["hash"], "its hash is the SHA-256 of the canonical form (recomputed in Python)")
    check(track["elevation"] and track["elevation"]["source"] == "copernicus-glo90/open-meteo" and any(p[1] != 0 for p in track["points"]),
          "it carries the relief")
    check(len(track["waypoints"]) == 4 and track["scale"] == 2.5 and track["road_width"] == 11, "waypoints and default settings are in the file")
    check(FAKE_TOKEN not in text and "token" not in text.lower(), "no token in the file")
    ob = track.get("objects") or {}
    check(ob.get("v") == 1 and [it[0] for it in ob.get("items", [])] == ["pagoda", "pagoda"] and "2 objets posés" in page.inner_text("#export-status").replace("\u00a0", " "),
          "the two objects placed are in the file (outside the hash, which still matches): %s" % ob.get("items"))
    sc = track.get("scenery") or {}
    status = page.inner_text("#export-status").replace("\u00a0", " ").replace("\u202f", " ")
    kinds = sorted(set(b[6] for b in sc.get("buildings", [])))
    check(sc.get("v") == 1 and len(sc.get("buildings", [])) > 20 and kinds == [0, 1, 2, 4] and [w["kind"] for w in sc.get("water", [])] == ["pond"]
          and "Décor : " in status and "bâtiments" in status and "cultures" in status,
          "the file carries the place's scenery read from Overture Maps (simulated): %d buildings, kinds %s, water %s; « %s »"
          % (len(sc.get("buildings", [])), kinds, [w["kind"] for w in sc.get("water", [])], status[status.find("Décor"):]))
    roads = sc.get("roads")
    check(isinstance(roads, list) and len(roads) > 0 and all(len(r) >= 7 and len(r) % 2 == 1 and r[0] in (0, 1, 2, 3) for r in roads)
          and "rues gardées, fermées par des barrières" in status,
          "the file carries the streets round the course, from the roads loaded: %d (« %s »)"
          % (len(roads or []), status[status.find("Décor"):]))
    cells = page.evaluate("(cv) => window.CircuitCore.coverCells(cv).join('')", sc.get("cover"))
    check("c" in cells and "f" in cells and "a" in cells, "its cover grid holds crops, forest and the pond")
    check(len(net.overture_calls) >= 4 and page.locator(".leaflet-roads-pane path, .leaflet-pane canvas").count() > 0,
          "the archives were read by ranges (%d requests) and the scenery is drawn on the map" % len(net.overture_calls))
    shot(page, shots, "desktop-scenery.png")
    # Without the scenery: unticked, the file has none, and says so for « Ouvrir ».
    page.click("#tabbtn-settings")
    page.uncheck("#f-scenery")
    plain_track = page.evaluate("window.circuitEditor.prepareExport().then(o => [('scenery' in o.track), o.track.editor.scenery])")
    check(plain_track == [False, False], "« Décor du lieu réel » unticked: no scenery in the file, editor.scenery = false")
    page.check("#f-scenery")
    # Overture down: the file is written without its scenery, and the page says why.
    net.overture_down = True
    page.evaluate("window.circuitEditor.forgetScenery()")
    down = page.evaluate("window.circuitEditor.prepareExport().then(o => 'scenery' in o.track)")
    said = page.inner_text("#export-status")
    check(down is False and "Décor laissé de côté" in said, "Overture Maps down: the file without scenery, and why (« %s »)" % said)
    net.overture_down = False
    # The browser logs the 503 it was given on purpose.
    errors[:] = [e for e in errors if "status of 503" not in e]
    page.click("#tabbtn-send")
    node = shutil.which("node")
    if node:
        res = subprocess.run([node, str(HERE / "validate.mjs"), str(target)], capture_output=True, text=True)
        check(res.returncode == 0, "schema and format rules (test/validate.mjs): %s" % (res.stdout.strip() or res.stderr.strip()))
    else:
        print("  note: node not found, schema validation of the download skipped")
    in_page = page.evaluate("(text) => { const c = window.CircuitCore.parseTrack(text); return c.ok && c.check.ok; }", text)
    check(in_page, "the core reads the file back and finds nothing wrong")

    # Copy.
    try:
        context.grant_permissions(["clipboard-read", "clipboard-write"])
    except Exception:                        # noqa: BLE001 - WebKit has no such permission
        pass
    page.click("#copy")
    page.wait_for_function("/copié|refusé la copie/.test(document.getElementById('export-status').textContent)")
    status = page.inner_text("#export-status").replace(" ", " ")
    check("copié" in status or "refusé la copie" in status, "« Copier »: %s" % status)

    # Send: the token stays out of storage unless asked, the catalogue conflict is retried once.
    check(page.locator("#send").is_disabled(), "« Envoyer au jeu » is off without a token")
    page.fill("#f-token", FAKE_TOKEN)
    check(page.evaluate("Object.keys(localStorage).every(k => !localStorage.getItem(k).includes('%s'))" % FAKE_TOKEN),
          "the token is not stored when « mémoriser » is not ticked")
    page.click("#send")
    page.wait_for_selector("#send-status .done", timeout=30000)
    sent = page.inner_text("#send-status").replace(" ", " ")
    check("Circuits perso → Actualiser" in sent, "after sending: what to do in the game")
    check("raw.githubusercontent.com/stefan-cambodia/stefan-cambodia.github.io/main/tracks/essai-de-bout-en-bout.cambotrack.json" in sent,
          "after sending: the URLs of the circuit and the catalogue")
    methods = [(m, p.split("/contents/")[-1]) for m, p, _, _, _ in net.github_log]
    check(methods == [("GET", "tracks/essai-de-bout-en-bout.cambotrack.json"), ("PUT", "tracks/essai-de-bout-en-bout.cambotrack.json"),
                      ("GET", "tracks/index.json"), ("PUT", "tracks/index.json"),
                      ("GET", "tracks/index.json"), ("PUT", "tracks/index.json")],
          "GitHub: circuit, then catalogue; on the 409 the sha is read again and the write retried once")
    check(all(p.startswith("/repos/stefan-cambodia/stefan-cambodia.github.io/contents/") for _, p, _, _, _ in net.github_log),
          "GitHub: only the contents of the one repository are touched")
    check(all(q == "ref=main" for m, _, q, _, _ in net.github_log if m == "GET") and
          all(json.loads(b)["branch"] == "main" for m, _, _, _, b in net.github_log if m == "PUT"), "GitHub: branch main")
    catalog = json.loads(net.github_files["tracks/index.json"][1])
    ids = [e["id"] for e in catalog["tracks"]]
    check(ids == ["someone-else", "essai-de-bout-en-bout"], "the catalogue keeps the entry written meanwhile and gains ours: %s" % ids)
    entry = catalog["tracks"][-1]
    published = json.loads(net.github_files["tracks/essai-de-bout-en-bout.cambotrack.json"][1])
    check(entry["hash"] == published["hash"] and entry["file"] == "essai-de-bout-en-bout.cambotrack.json" and len(entry["bbox"]) == 4,
          "the catalogue entry names the file and carries its hash and its box")
    check(hashlib.sha256(canonical_text(published).encode("utf-8")).hexdigest() == published["hash"], "the published file has a correct hash")
    check(all("token" not in (b or "").lower() and FAKE_TOKEN not in (b or "") for _, _, _, _, b in net.github_log),
          "the token travels in the Authorization header only")
    # Sending again updates the same file, with its sha.
    net.github_log.clear()
    page.click("#send")
    page.wait_for_function("document.querySelector('#send-status .done') && !document.getElementById('send').disabled", timeout=30000)
    puts = [json.loads(b) for m, _, _, _, b in net.github_log if m == "PUT"]
    check(len(puts) == 2 and all("sha" in b for b in puts), "sending again replaces the file and the entry (sha given)")
    check(len(json.loads(net.github_files["tracks/index.json"][1])["tracks"]) == 2, "no double entry in the catalogue")
    # A bad token: a message in French that says what to do.
    page.fill("#f-token", "wrong")
    page.click("#send")
    page.wait_for_function("document.getElementById('send-status').classList.contains('bad')", timeout=30000)
    check("401" in page.inner_text("#send-status") and "jeton" in page.inner_text("#send-status"), "a refused token is explained")
    page.fill("#f-token", FAKE_TOKEN)
    page.check("#f-remember")
    check(page.evaluate("localStorage.getItem('circuit-editor.github-token')") == FAKE_TOKEN, "« mémoriser »: the token is kept in localStorage")
    page.uncheck("#f-remember")
    check(page.evaluate("localStorage.getItem('circuit-editor.github-token')") is None, "unticking forgets it at once")
    shot(page, shots, "desktop-sent.png")

    # « Circuits publiés »: the list from GitHub, « Retirer » asked twice, the catalogue first, then the file.
    page.fill("#f-token", "")
    page.click("#published-load")
    check("jeton" in page.inner_text("#published-status"), "the published circuits need the token")
    page.fill("#f-token", FAKE_TOKEN)
    page.click("#published-load")
    page.wait_for_function("document.querySelectorAll('#published li.circuit').length === 2", timeout=30000)
    names = page.inner_text("#published")
    check("Autre" in names and "bout en bout" in names.lower(), "both circuits of the catalogue are listed")
    row = page.locator("#published li.circuit", has_text="Autre")
    row.locator("button", has_text="Retirer").click()
    check(page.locator("#published li.asking").count() == 1, "« Retirer » asks first")
    page.locator("#published li.asking button", has_text="Annuler").click()
    check(page.locator("#published li.asking").count() == 0 and len(json.loads(net.github_files["tracks/index.json"][1])["tracks"]) == 2,
          "« Annuler »: nothing is touched")
    net.github_files["tracks/someone-else.cambotrack.json"] = ("f00d", b"{}")
    net.github_log.clear()
    page.locator("#published li.circuit", has_text="Autre").locator("button", has_text="Retirer").click()
    page.locator("#published li.asking button", has_text="Oui, retirer").click()
    try:
        page.wait_for_function("document.getElementById('published-status').textContent.includes('retiré')", timeout=15000)
    except Exception:
        print("DEBUG", page.inner_text("#published-status"), net.github_log[-4:])
        raise
    page.wait_for_function("document.querySelectorAll('#published li.circuit').length === 1", timeout=30000)
    left = json.loads(net.github_files["tracks/index.json"][1])["tracks"]
    writes = [(m, p.split("/contents/")[-1]) for m, p, _, _, _ in net.github_log if m in ("PUT", "DELETE")]
    check([e["id"] for e in left] == ["essai-de-bout-en-bout"] and "tracks/someone-else.cambotrack.json" not in net.github_files,
          "« Oui, retirer »: its line leaves the catalogue and its file the site, the other circuit stays")
    check(writes == [("PUT", "tracks/index.json"), ("DELETE", "tracks/someone-else.cambotrack.json")], "the catalogue first, then the file (%s)" % writes)
    shot(page, shots, "desktop-published.png")

    # Stage mode, tracks off.
    page.click("#tabbtn-trace")
    page.click("#kind-stage")
    check(page.evaluate("window.circuitEditor.current.route.legs.length") == 3 and page.locator(".wp.finish").count() == 1,
          "« Spéciale »: one leg fewer, the last waypoint is the finish")
    page.uncheck("#allow-tracks")
    page.wait_for_timeout(100)
    check(page.evaluate("window.circuitEditor.current.settings.allowed_classes.includes('track')") is False,
          "« Autoriser les pistes » off: tracks leave the allowed classes")
    messages = page.inner_text("#messages").replace(" ", " ")
    lost = page.locator(".wp.lost").count()
    check(lost > 0 or "Tronçon" in messages or page.evaluate("window.circuitEditor.current.route.ok"),
          "the course reacts to the change of classes (lost waypoints: %d)" % lost)
    shot(page, shots, "desktop-stage-no-tracks.png")
    page.check("#allow-tracks")
    page.click("#kind-loop")
    page.wait_for_function("window.circuitEditor.current.route.ok")

    # Clear, undo.
    page.click("#clear")
    check(page.locator(".wp").count() == 0, "« Tout effacer » empties the drawing")
    page.keyboard.press("Control+z")
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 4")
    shot(page, shots, "desktop-course.png")
    page.close()
    return target


def mark_point(page, i):
    """Where the mark of object i is on the screen."""
    return page.evaluate("""(i) => { const o = window.circuitEditor.state.objects[i];
        const p = window.circuitEditor.map.latLngToContainerPoint([o.lat, o.lon]), r = document.getElementById('map').getBoundingClientRect();
        return [r.left + p.x, r.top + p.y]; }""", i)


def objects_run(page, shots):
    """The Objets tab: the library, placing on the map, turning, moving, deleting, undo."""
    page.click("#tabbtn-objects")
    lib_n = page.evaluate("window.CIRCUIT_OBJECTS.objects.length")
    tiles = page.locator("#obj-lib .otile").count()
    check(lib_n > 250 and tiles == lib_n, "the library of the game's objects: %d tiles with their thumbnails" % tiles)
    first = page.evaluate("Array.from(document.querySelectorAll('#obj-lib .otile')).slice(0, 3).map(b => b.dataset.kind)")
    check(first[0].startswith("house_stilt"), "Cambodia first: the list opens on the Khmer houses (%s)" % ", ".join(first))
    page.fill("#obj-search", "pagode")
    names = page.inner_text("#obj-lib")
    check(page.locator("#obj-lib .otile").count() >= 1 and "Pagode" in names, "search « pagode » finds the pagoda")
    page.fill("#obj-search", "ELEPHANT")
    check(page.locator("#obj-lib .otile").count() >= 5, "the search ignores case and accents (« ELEPHANT » finds the éléphants)")
    page.fill("#obj-search", "")
    page.select_option("#obj-group", "khmer_houses")
    n_h = page.locator("#obj-lib .otile").count()
    check(n_h == page.evaluate("window.CIRCUIT_OBJECTS.objects.filter(e => e.g === 'khmer_houses').length") and n_h >= 5,
          "a family shows its own objects (%d Khmer houses)" % n_h)
    page.select_option("#obj-group", "")
    page.fill("#obj-search", "pagode")
    page.click("#obj-lib .otile[data-kind=pagoda]")
    check("Cliquez sur la carte" in page.inner_text("#obj-armed"), "a chosen object waits for a click on the map")
    # 45 m north of a point of the course.
    spot = page.evaluate("""() => { const l = window.circuitEditor.current.route.line, k = Math.floor(l.lat.length / 3);
        return [l.lat[k] + 0.0004, l.lon[k]]; }""")
    click_latlon(page, spot[0], spot[1])
    page.wait_for_function("window.circuitEditor.state.objects.length === 1")
    o = page.evaluate("window.circuitEditor.state.objects[0]")
    check(o["kind"] == "pagoda" and abs(o["lat"] - spot[0]) < 2e-5 and abs(o["lon"] - spot[1]) < 2e-5 and page.evaluate("window.circuitEditor.state.waypoints.length") == 4,
          "a click places it where clicked, and adds no waypoint")
    check(page.evaluate("""(() => { const e = window.circuitEditor, o = e.state.objects[0], l = e.current.route.line;
        let best = 1e9, bi = 0; for (let i = 0; i < l.lat.length; i++) { const d = (l.lat[i] - o.lat) ** 2 + ((l.lon[i] - o.lon) * Math.cos(o.lat * Math.PI / 180)) ** 2; if (d < best) { best = d; bi = i; } }
        const want = Math.atan2((l.lon[bi] - o.lon) * Math.cos(o.lat * Math.PI / 180), l.lat[bi] - o.lat) * 180 / Math.PI;
        return Math.abs(((o.heading - want) % 360 + 540) % 360 - 180) < 1; })()"""), "a new object faces the nearest point of the course (heading %s°)" % o["heading"])
    check(page.locator(".omark").count() == 1 and page.locator(".leaflet-objshapes-pane path:not(.oghost)").count() == 2,
          "on the map: its mark with its thumbnail, its outline at its size and its front arrow")
    check(page.locator("#obj-sel").is_visible() and "Pagode" in page.inner_text("#obj-sel") and "× 1" in page.inner_text("#obj-placed"),
          "the panel shows the object placed and the list of objects")
    click_latlon(page, spot[0] + 0.0005, spot[1] + 0.0006)
    page.wait_for_function("window.circuitEditor.state.objects.length === 2")
    page.keyboard.press("Escape")
    check(page.inner_text("#obj-armed").strip() == "" and not page.evaluate("window.circuitEditor.objUi.armed"), "Échap stops placing")
    h0 = page.evaluate("window.circuitEditor.state.objects[1].heading")
    page.keyboard.press("r")
    h1 = page.evaluate("window.circuitEditor.state.objects[1].heading")
    page.keyboard.press("Shift+R")
    page.keyboard.press("Shift+R")
    h2 = page.evaluate("window.circuitEditor.state.objects[1].heading")
    check(round((h1 - h0) % 360, 1) == 15 and round((h0 - h2) % 360, 1) == 15, "R turns the chosen object by 15°, Maj+R the other way")
    page.click("#obj-turn")
    check(round((page.evaluate("window.circuitEditor.state.objects[1].heading") - h2) % 360, 1) == 90, "« Tourner de 90° »")
    page.fill("#obj-size", "1.5")
    page.dispatch_event("#obj-size", "change")
    check(page.evaluate("window.circuitEditor.state.objects[1].size") == 1.5, "the size slider: × 1,5")
    page.keyboard.press("Control+z")
    check(page.evaluate("window.circuitEditor.state.objects[1].size") == 1, "Ctrl+Z undoes the size in one step")
    # « Retoucher »: taller, its first main colour blue; one undo step each; written in the file (checked below).
    page.evaluate("document.getElementById('obj-retouch').open = true")
    pal = page.evaluate("(() => { const e = window.circuitEditor; return (window.CIRCUIT_OBJECTS.objects.find(o => o.id === e.state.objects[1].kind) || {}).pal || []; })()")
    check(len(pal) >= 1 and page.locator("#obj-colors input[type=color]").count() == len(pal),
          "« Retoucher »: one colour to change for each main colour of the object (%s)" % pal)
    page.fill("#obj-sy", "1.5")
    page.dispatch_event("#obj-sy", "change")
    page.locator("#obj-colors input[type=color]").first.fill("#2050c0")
    page.dispatch_event("#obj-colors input[type=color] >> nth=0", "change")
    rt = page.evaluate("window.circuitEditor.state.objects[1].retouch")
    check(rt == {"stretch": [1, 1.5, 1], "colors": [[pal[0], "#2050c0"]]} and page.locator(".omark.retouched").count() == 1
          and "retouché" in page.inner_text("#obj-retouch-mark"),
          "taller and blue: the retouch kept with the object, its mark ringed on the map (%s)" % rt)
    page.keyboard.press("Control+z")
    check(page.evaluate("window.circuitEditor.state.objects[1].retouch") == {"stretch": [1, 1.5, 1]}, "Ctrl+Z takes back the colour alone")
    page.keyboard.press("Control+y")
    check(page.evaluate("window.circuitEditor.state.objects[1].retouch") == rt, "Ctrl+Y gives it back")
    # A drag moves the first one.
    before = page.evaluate("window.circuitEditor.state.objects[0]")
    x, y = mark_point(page, 0)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 20, y + 10, steps=4)
    page.mouse.move(x + 40, y + 20, steps=4)
    page.mouse.up()
    page.wait_for_function("window.circuitEditor.state.objects[0].lon > %r" % (before["lon"] + 1e-6))
    moved = page.evaluate("window.circuitEditor.state.objects[0]")
    check(moved["lat"] < before["lat"] and moved["lon"] > before["lon"] and page.evaluate("window.circuitEditor.state.waypoints.length") == 4,
          "dragging a mark moves its object (and nothing else)")
    page.keyboard.press("Control+z")
    check(page.evaluate("window.circuitEditor.state.objects[0].lat") == before["lat"], "Ctrl+Z puts it back")
    # Delete with the key, back with Ctrl+Z; a right click deletes too.
    page.evaluate("window.circuitEditor.objUi.selected")
    x, y = mark_point(page, 1)
    page.mouse.click(x, y)
    page.keyboard.press("Delete")
    check(page.evaluate("window.circuitEditor.state.objects.length") == 1, "Suppr deletes the chosen object")
    page.keyboard.press("Control+z")
    x, y = mark_point(page, 1)
    page.mouse.click(x, y, button="right")
    check(page.evaluate("window.circuitEditor.state.objects.length") == 1, "a right click on a mark deletes its object")
    page.keyboard.press("Control+z")
    check(page.evaluate("window.circuitEditor.state.objects.length") == 2 and page.locator(".omark").count() == 2, "and Ctrl+Z brings it back")
    rows_run(page, shots)
    shot(page, shots, "desktop-objects.png")


def hover_latlon(page, lat, lon):
    x, y = page.evaluate("""([lat, lon]) => { const p = window.circuitEditor.map.latLngToContainerPoint([lat, lon]),
        r = document.getElementById('map').getBoundingClientRect(); return [r.left + p.x, r.top + p.y]; }""", [lat, lon])
    page.mouse.move(x, y)


def spots_run(page, shots):
    """Gates and ramps placed by hand: on the course, in the file, a click on a mark takes it away, undo; then back to the defaults."""
    page.click("#tabbtn-trace")
    page.evaluate("document.getElementById('spots-box').open = true")
    check(page.locator("#spot-jump").is_hidden(), "ramps left to the game: nothing to place")
    page.select_option("#f-jumps-mode", "hand")
    page.wait_for_function("window.circuitEditor.current.result && Array.isArray(window.circuitEditor.current.result.track.jumps)")
    check(page.evaluate("window.circuitEditor.current.result.track.jumps.length") == 0, "ramps by hand, none placed yet: an empty list in the file")
    page.click("#spot-jump")
    check(page.locator("#map.placing").count() == 1 and page.locator("#spot-hint").is_visible(), "« Poser des tremplins »: the map waits for a click on the course")
    # Two points of the course on the screen, clear of the waypoints, the objects and each other.
    l = page.evaluate("""() => { const e = window.circuitEditor, l = e.current.route.line, m = e.map, size = m.getSize();
        const marks = e.state.waypoints.map(w => m.latLngToContainerPoint([w.lat, w.lon])).concat(e.state.objects.map(o => m.latLngToContainerPoint([o.lat, o.lon])));
        const got = [];
        for (let f = 0.2; f < 0.9 && got.length < 2; f += 0.01) {
          const i = Math.floor(l.lat.length * f), p = m.latLngToContainerPoint([l.lat[i], l.lon[i]]);
          if (p.x < 40 || p.y < 40 || p.x > size.x - 40 || p.y > size.y - 40) continue;
          if (marks.some(q => q.distanceTo(p) < 45) || got.some(g => g.p.distanceTo(p) < 120)) continue;
          got.push({ p: p, ll: [l.lat[i], l.lon[i]] });
        }
        return got.length === 2 ? got[0].ll.concat(got[1].ll) : null; }""")
    check(l is not None, "two clear points of the course on the screen")
    click_latlon(page, l[0] + 0.0012, l[1] + 0.0012)
    check(page.evaluate("window.circuitEditor.state.jumpSpots.length") == 0, "a click away from the course places nothing")
    click_latlon(page, l[0], l[1])
    click_latlon(page, l[2], l[3])
    try:
        page.wait_for_function("window.circuitEditor.current.result.track.jumps.length === 2", timeout=8000)
    except Exception:
        print("DEBUG", page.evaluate("""() => { const e = window.circuitEditor; return { spots: e.state.jumpSpots, jumps: e.current.result.track.jumps,
            notes: e.current.result.notes, warn: e.current.result.warnings.map(w => w.code), zoom: e.map.getZoom() }; }"""))
        raise
    check(True, "two clicks on the course: two ramps in the file")
    check(page.locator("#spot-list li").count() == 2 and page.inner_text("#st-jumps").strip() == "2", "the list and the figures say two ramps")
    page.wait_for_function("document.querySelectorAll('.jump-mark').length === 2", timeout=5000)
    check(True, "the file's two ramps drawn on the course")
    shot(page, shots, "desktop-ramps.png")
    s = page.evaluate("window.circuitEditor.state.jumpSpots[0]")
    click_latlon(page, s[0], s[1])
    page.wait_for_function("window.circuitEditor.state.jumpSpots.length === 1")
    check(True, "a click on a ramp's mark takes it away")
    page.keyboard.press("Control+z")
    page.wait_for_function("window.circuitEditor.state.jumpSpots.length === 2")
    check(True, "Ctrl+Z puts it back")
    # An object standing on the course: placing ramps, a click on its mark places a ramp, it does not select it.
    page.keyboard.press("Escape")
    page.click("#tabbtn-objects")
    page.fill("#obj-search", "palmier")
    page.click("#obj-lib .otile[data-kind=palm_a]")
    page.click(".objmode .seg-btn[data-mode=one]")
    mid = page.evaluate("""() => { const e = window.circuitEditor, l = e.current.route.line, m = e.map, size = m.getSize();
        const marks = e.state.waypoints.map(w => [w.lat, w.lon]).concat(e.state.objects.map(o => [o.lat, o.lon]), e.state.jumpSpots, e.state.gateSpots)
          .map(p => m.latLngToContainerPoint(p));
        for (let f = 0.05; f < 0.95; f += 0.01) {
          const i = Math.floor(l.lat.length * f), p = m.latLngToContainerPoint([l.lat[i], l.lon[i]]);
          if (p.x < 40 || p.y < 40 || p.x > size.x - 40 || p.y > size.y - 40) continue;
          if (!marks.some(q => q.distanceTo(p) < 45)) return [l.lat[i], l.lon[i]];
        }
        return null; }""")
    n_obj = page.evaluate("window.circuitEditor.state.objects.length")
    click_latlon(page, *mid)
    page.wait_for_function("window.circuitEditor.state.objects.length === %d" % (n_obj + 1))
    page.keyboard.press("Escape")
    page.fill("#obj-search", "")
    page.click("#tabbtn-trace")
    page.click("#spot-jump")
    n_j = page.evaluate("window.circuitEditor.state.jumpSpots.length")
    page.evaluate("window.circuitEditor.objUi.selected = -1")
    x, y = mark_point(page, n_obj)
    page.mouse.click(x, y)
    page.wait_for_function("window.circuitEditor.state.jumpSpots.length === %d" % (n_j + 1), timeout=5000)
    check(page.evaluate("window.circuitEditor.objUi.selected") == -1, "placing ramps, a click on an object's mark places a ramp there (the object is not selected)")
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+z")
    page.wait_for_function("window.circuitEditor.state.objects.length === %d && window.circuitEditor.state.jumpSpots.length === %d" % (n_obj, n_j))
    page.keyboard.press("Escape")
    check(page.locator("#map.placing").count() == 0, "Échap stops placing")
    # Gates by hand: the automatic ones go, the one placed stays.
    page.select_option("#f-gates-mode", "hand")
    page.click("#spot-gate")
    click_latlon(page, l[0], l[1])
    page.wait_for_function("window.circuitEditor.current.result.track.gates.length === 1")
    check(True, "gates by hand: the one placed, none of the automatic ones")
    page.keyboard.press("Escape")
    # Back to the defaults: the file is the one it was (no jumps field, gates on the straights).
    page.select_option("#f-gates-mode", "auto")
    page.select_option("#f-jumps-mode", "game")
    page.wait_for_function("window.circuitEditor.current.result.track.jumps === undefined")
    check(page.locator("#spot-jump").is_hidden(), "ramps back to the game: no field in the file, the spots kept aside")


def stretches_run(page, shots):
    """Kinds of place along the course: a kind chosen, a click on the course starts a stretch;
    coloured on the map, changed in one click from its popup, a mark taken away and put back."""
    page.click("#tabbtn-trace")
    page.evaluate("document.getElementById('stretch-box').open = true")
    hash0 = page.evaluate("window.circuitEditor.current.result.track.hash")
    check(page.evaluate("window.circuitEditor.current.result.track.stretches") is None, "no stretches: no field in the file")
    check(page.locator("#stretch-kinds button").count() == 7, "six kinds and the game's countryside to choose from")
    page.click("#stretch-kinds button[data-kind=market]")
    check(page.locator("#map.placing").count() == 1 and page.locator("#stretch-hint").is_visible(), "a kind chosen: the map waits for a click on the course")
    l = page.evaluate("""() => { const e = window.circuitEditor, l = e.current.route.line, m = e.map, size = m.getSize();
        const marks = e.state.waypoints.map(w => [w.lat, w.lon]).concat(e.state.objects.map(o => [o.lat, o.lon]), e.state.jumpSpots, e.state.gateSpots)
          .map(p => m.latLngToContainerPoint(p));
        const got = [];
        for (let f = 0.02; f < 0.98 && got.length < 3; f += 0.005) {
          const i = Math.floor(l.lat.length * f), p = m.latLngToContainerPoint([l.lat[i], l.lon[i]]);
          if (p.x < 30 || p.y < 30 || p.x > size.x - 30 || p.y > size.y - 30) continue;
          if (marks.some(q => q.distanceTo(p) < 30) || got.some(g => g.p.distanceTo(p) < 60)) continue;
          got.push({ p: p, ll: [l.lat[i], l.lon[i]] });
        }
        return got.length === 3 ? got.map(g => g.ll) : null; }""")
    check(l is not None, "three clear points of the course on the screen")
    click_latlon(page, *l[0])
    page.click("#stretch-kinds button[data-kind=beach]")
    click_latlon(page, *l[2])
    page.wait_for_function("(window.circuitEditor.current.result.track.stretches || {items: []}).items.length === 2", timeout=8000)
    t = page.evaluate("window.circuitEditor.current.result.track")
    check([it[2] for it in t["stretches"]["items"]] == ["market", "beach"] and len(t["editor"]["stretch_marks"]) == 2,
          "two clicks: a market and a beach in the file, the marks kept for the editor")
    check(t["hash"] == hash0, "the stretches leave the hash as it was")
    check(page.locator("#stretch-list li").count() == 2 and page.inner_text("#stretch-count").strip() == "(2)", "the box lists the two stretches")
    check(page.locator(".leaflet-stretches-pane path.leaflet-interactive").count() == 2, "both stretches coloured on the course")
    page.keyboard.press("Escape")
    check(page.locator("#map.placing").count() == 0 and page.evaluate("window.circuitEditor.stretchUi.armed") is None, "Échap stops placing")
    # A click on the market's stretch: its popup, a button per kind; one click makes it a boulevard.
    click_latlon(page, *l[1])
    page.wait_for_selector(".stretch-pop", timeout=5000)
    check(page.locator(".stretch-pop .kinds button").count() == 7, "the stretch's popup offers every kind")
    shot(page, shots, "desktop-stretches.png")
    page.click(".stretch-pop .kinds button:has-text('Boulevard')")
    page.wait_for_function("window.circuitEditor.current.result.track.stretches.items[0][2] === 'boulevard'", timeout=5000)
    page.wait_for_function("document.querySelectorAll('.stretch-pop').length === 0", timeout=3000)
    check(True, "one click in the popup: the market is a boulevard, the popup closed")
    page.keyboard.press("Control+z")
    page.wait_for_function("window.circuitEditor.current.result.track.stretches.items[0][2] === 'market'", timeout=5000)
    check(True, "Ctrl+Z gives the market back")
    m = page.evaluate("window.circuitEditor.state.stretchMarks[1]")
    click_latlon(page, m[0], m[1])
    page.wait_for_function("window.circuitEditor.state.stretchMarks.length === 1")
    check(page.evaluate("window.circuitEditor.current.result.track.stretches.items.length") == 1, "a click on a boundary takes it away: the market goes round the loop")
    page.keyboard.press("Control+z")
    page.wait_for_function("window.circuitEditor.state.stretchMarks.length === 2")
    check(True, "Ctrl+Z puts the boundary back")


def rows_run(page, shots):
    """The ghost under the pointer, R while placing, a row, a row along the course; all undone after."""
    ghost = "document.querySelectorAll('.leaflet-objshapes-pane path.oghost[stroke-dasharray]').length"
    page.fill("#obj-search", "palmier")
    page.click("#obj-lib .otile[data-kind=palm_a]")
    l = page.evaluate("""() => { const l = window.circuitEditor.current.route.line, k = Math.floor(l.lat.length / 2), j = Math.floor(l.lat.length * 0.6);
        return [l.lat[k], l.lon[k], l.lat[j], l.lon[j]]; }""")
    hover_latlon(page, l[0] + 0.0003, l[1])
    page.wait_for_function("%s >= 1" % ghost)
    check(page.evaluate(ghost) >= 1, "with an object chosen, its outline follows the pointer before the click")
    page.keyboard.press("r")
    check(page.evaluate("window.circuitEditor.objUi.manual") is True, "R while placing turns what is about to be placed")
    page.keyboard.press("Escape")
    n0 = page.evaluate("window.circuitEditor.state.objects.length")
    # A straight row of 50 m every 10 m: 6 palms, one Ctrl+Z.
    page.click("#obj-lib .otile[data-kind=palm_a]")
    page.click(".objmode .seg-btn[data-mode=row]")
    page.fill("#obj-gap", "10")
    a = [l[0] + 0.0003, l[1]]
    b = [l[0] + 0.0003, l[1] + 50 / (111320 * 0.9728)]
    click_latlon(page, *a)
    check("finit" in page.inner_text("#obj-armed"), "« En ligne »: a first click, then it asks where the row ends")
    hover_latlon(page, *b)
    page.wait_for_function("%s >= 6" % ghost)
    click_latlon(page, *b)
    page.wait_for_function("window.circuitEditor.state.objects.length === %d" % (n0 + 6))
    check(True, "a row of 50 m with a gap of 10 m: 6 objects placed at once")
    page.keyboard.press("Control+z")
    check(page.evaluate("window.circuitEditor.state.objects.length") == n0, "one Ctrl+Z takes the whole row away")
    # Along the course, 20 m off, between two points of it.
    page.click(".objmode .seg-btn[data-mode=course]")
    page.fill("#obj-gap", "15")
    click_latlon(page, l[0] + 0.00018, l[1])
    click_latlon(page, l[2] + 0.00018, l[3])
    page.wait_for_function("window.circuitEditor.state.objects.length > %d" % (n0 + 2))
    res = page.evaluate("""(n0) => { const e = window.circuitEditor, l = e.current.route.line, objs = e.state.objects.slice(n0);
        const m = 111320, c = Math.cos(objs[0].lat * Math.PI / 180), out = { n: objs.length, dist: [], facing: 0 };
        objs.forEach((o) => {
          let best = 1e18, qx = 0, qy = 0;
          for (let i = 0; i < l.lat.length; i++) {
            const j = (i + 1) % l.lat.length, ax = (l.lon[i] - o.lon) * m * c, ay = (l.lat[i] - o.lat) * m, bx = (l.lon[j] - o.lon) * m * c, by = (l.lat[j] - o.lat) * m;
            const dx = bx - ax, dy = by - ay, t = Math.max(0, Math.min(1, -(ax * dx + ay * dy) / (dx * dx + dy * dy || 1))), px = ax + dx * t, py = ay + dy * t, d = px * px + py * py;
            if (d < best) { best = d; qx = px; qy = py; }
          }
          out.dist.push(Math.sqrt(best));
          const want = Math.atan2(qx, qy) * 180 / Math.PI;
          const off = Math.abs(((o.heading - want) % 360 + 540) % 360 - 180);
          if (off < 10) out.facing++;
          out.worst = Math.max(out.worst || 0, off); });
        return out; }""", n0)
    d = sorted(res["dist"])
    mid = d[len(d) // 2]
    near = sum(1 for v in d if abs(v - mid) < 1.0)
    check(res["n"] >= 3 and near >= 0.8 * res["n"] and res["facing"] >= 0.8 * res["n"] and res["worst"] < 30,
          "« Le long du tracé »: %d objects, %d of them %.1f m from the course (± 1 m), %d facing it within 10° (in a bend: within %.0f°)"
          % (res["n"], near, mid, res["facing"], res["worst"]))
    shot(page, shots, "desktop-objects-row.png")
    page.keyboard.press("Control+z")
    page.fill("#obj-gap", "")
    page.click(".objmode .seg-btn[data-mode=one]")
    check(page.locator("#obj-gap").is_hidden(), "one by one: no spacing to give")
    page.keyboard.press("Escape")
    page.fill("#obj-search", "")
    check(page.evaluate("window.circuitEditor.state.objects.length") == n0, "undone, the two objects of before remain")


def reopen_run(context, net, errors, base, shots, target):
    print("Reopening the downloaded file in a fresh page")
    net.overpass_down = set()
    calls = len(net.overpass_calls)
    page = new_page(context, errors, base, 1280, 800)
    page.click("#tabbtn-send")
    page.set_input_files("#open-file", str(target))
    page.wait_for_function("document.getElementById('export-status').textContent.includes('recalculé')", timeout=30000)
    said = page.inner_text("#export-status").replace("\u00a0", " ")
    check(len(net.overpass_calls) == calls and "reprises de cet ordinateur" in said,
          "« Ouvrir » takes the roads kept on the computer: Overpass is not asked (« %s »)" % said[-90:])
    st = page.evaluate("""() => { const e = window.circuitEditor;
        return { n: e.state.waypoints.length, ok: e.current.route.ok, kind: e.state.kind, lost: e.state.waypoints.filter(w => w.edge < 0).length }; }""")
    check(st == {"n": 4, "ok": True, "kind": "loop", "lost": 0}, "the route is rebuilt from the file's waypoints: %s" % st)
    check(page.input_value("#f-name") == "Essai de bout en bout" and page.input_value("#f-id") == "essai-de-bout-en-bout",
          "name and identifier come back from the file")
    check(page.input_value("#f-rsmooth") == "300", "the relief smoothing comes back from the file")
    # Same roads, same settings: the same circuit, hash for hash.
    original = json.loads(pathlib.Path(target).read_text(encoding="utf-8"))
    again = page.evaluate("window.circuitEditor.prepareExport().then(o => o.track.hash)")
    check(again == original["hash"], "exported again, the reopened circuit has the same hash")
    objs = page.evaluate("window.circuitEditor.prepareExport().then(o => o.track.objects)")
    check(objs == original["objects"] and page.locator(".omark").count() == 2,
          "« Ouvrir » puts the objects back on the map, where they were: exported again, the same items")
    st = page.evaluate("window.circuitEditor.prepareExport().then(o => o.track.stretches)")
    check(st == original.get("stretches") and st is not None and page.evaluate("window.circuitEditor.state.stretchMarks.length") == 2,
          "« Ouvrir » gives the stretches' boundaries back: exported again, the same stretches")
    shot(page, shots, "desktop-reopened.png")
    page.close()

    # The roads forgotten, « Ouvrir » asks Overpass for the course's area, and they are kept again.
    page = new_page(context, errors, base, 1280, 800)
    forget_roads(page)
    page.click("#tabbtn-send")
    page.set_input_files("#open-file", str(target))
    page.wait_for_function("document.getElementById('export-status').textContent.includes('recalculé')", timeout=30000)
    check(len(net.overpass_calls) == calls + 1, "nothing kept: « Ouvrir » loads the roads of the course's area from Overpass")
    check(page.evaluate("window.circuitEditor.prepareExport().then(o => o.track.hash)") == original["hash"], "and the circuit has the same hash")
    page.click("#tabbtn-trace")
    page.wait_for_selector("#roads-kept:not([hidden])")
    check("1 zone" in page.inner_text("#roads-kept-text").replace("\u00a0", " "), "the roads just loaded are kept on the computer")
    page.close()


def stored_draft(page):
    text = page.evaluate("localStorage.getItem('circuit-editor.draft')")
    return json.loads(text) if text else None


def frame_and_load(page):
    page.evaluate("(pts) => window.circuitEditor.map.fitBounds(pts, { padding: [170, 170], animate: false })", [list(w) for w in WAYPOINTS])
    page.wait_for_function("document.getElementById('load-roads').textContent.includes('Charger')")
    page.click("#load-roads")
    page.wait_for_function("window.circuitEditor.graph.ways.length > 0", timeout=20000)


def draft_run(context, net, errors, base, shots):
    print("The drawing in progress, kept from one visit to the next")
    net.overpass_down = set()
    page = new_page(context, errors, base, 1280, 800)
    forget_roads(page)
    calls = len(net.overpass_calls)
    frame_and_load(page)
    check(len(net.overpass_calls) == calls + 1, "a view never loaded is asked for")
    page.wait_for_selector("#roads-kept:not([hidden])")
    page.close()
    # On a later visit the same view comes from the computer; a second click asks OpenStreetMap again.
    page = new_page(context, errors, base, 1280, 800)
    frame_and_load(page)
    said = page.inner_text("#toast").replace("\u00a0", " ")
    check(len(net.overpass_calls) == calls + 1 and "reprises de cet ordinateur" in said and "229 routes" in said,
          "the same view on a later visit: the roads kept, no request (« %s »)" % said)
    page.click("#load-roads")
    page.wait_for_function("document.getElementById('toast').textContent.includes('Aucune nouvelle route')")
    check(len(net.overpass_calls) == calls + 2, "a second click asks Overpass again")
    for lat, lon in WAYPOINTS:
        click_latlon(page, lat, lon)
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 4")
    page.click("#tabbtn-settings")
    page.fill("#f-name", "Tracé gardé")
    page.fill("#f-laps", "2")
    page.dispatch_event("#f-laps", "change")
    page.click("#tabbtn-relief")
    page.select_option("#f-rsmooth", "600")
    page.wait_for_function("document.getElementById('relief-status').textContent.includes('Relief chargé')", timeout=30000)
    page.wait_for_function("(() => { const t = localStorage.getItem('circuit-editor.draft') || '';"
                           " return t.includes('Tracé gardé') && t.includes('\"ele\"') && t.includes('\"f-laps\":\"2\"'); })()")
    kept = stored_draft(page)
    samples = page.evaluate("new Set(window.circuitEditor.current.plan.key).size")
    check(len(kept["waypoints"]) == 4 and kept["kind"] == "loop" and len(kept["ele"]) == samples and len(kept["box"]) == 4
          and len(kept["areas"]) == 1,
          "the drawing is kept as it is made: 4 waypoints, the form, the course's box, its areas, %d elevations" % len(kept["ele"]))
    before = page.evaluate("window.circuitEditor.prepareExport().then(o => o.track.hash)")
    asked = []
    page.on("dialog", lambda d: (asked.append(d.type), d.accept()))
    page.close(run_before_unload=True)
    if not page.is_closed():
        page.wait_for_event("close", timeout=10000)
    check(not asked, "leaving the page asks nothing: the drawing is kept")

    # A new visit: the page offers the drawing and draws nothing by itself.
    roads, heights = len(net.overpass_calls), len(net.elevation_calls)
    page = new_page(context, errors, base, 1280, 800, keep_offer=True)
    said = page.inner_text("#draft-text").replace("\u00a0", " ")
    check(page.locator("#draft").is_visible() and "« Tracé gardé »" in said and "4 points de passage" in said,
          "a new visit offers the drawing (« %s »)" % said)
    check(page.evaluate("window.circuitEditor.state.waypoints.length") == 0 and len(net.overpass_calls) == roads,
          "nothing is drawn and no road is asked for before « Reprendre »")
    shot(page, shots, "desktop-draft-offer.png")
    page.click("#draft-resume")
    page.wait_for_function("(() => { const t = document.getElementById('toast').textContent;"
                           " return t.includes('Tracé repris') && t.includes('4 points'); })()", timeout=30000)
    st = page.evaluate("(() => { const e = window.circuitEditor, v = (id) => document.getElementById(id).value;"
                       " return { n: e.state.waypoints.length, ok: e.current.route.ok, lost: e.state.waypoints.filter(w => w.edge < 0).length,"
                       " name: v('f-name'), id: v('f-id'), laps: v('f-laps'), smooth: v('f-rsmooth') }; })()")
    check(st == {"n": 4, "ok": True, "lost": 0, "name": "Tracé gardé", "id": "trace-garde", "laps": "2", "smooth": "600"},
          "« Reprendre »: the waypoints are back on their roads, with the form: %s" % st)
    said = page.inner_text("#toast").replace("\u00a0", " ")
    check(len(net.overpass_calls) == roads and "reprises de cet ordinateur" in said,
          "the roads the drawing was made on come from the computer: no request (« %s »)" % said)
    check(page.evaluate("window.circuitEditor.graph.ways.length") == 229, "all of them: 229 ways")
    page.wait_for_function("document.getElementById('relief-status').textContent.includes('Relief chargé')", timeout=30000)
    check(len(net.elevation_calls) == heights, "the elevations kept with the drawing are not asked for again")
    again = page.evaluate("window.circuitEditor.prepareExport().then(o => o.track.hash)")
    check(again == before, "the resumed circuit has the hash it had before the page was left")
    check(page.locator("#draft").is_hidden(), "the offer is gone once taken")
    shot(page, shots, "desktop-draft-resumed.png")
    forget_roads(page)
    page.close()

    # The roads no longer on the computer: « Reprendre » asks Overpass for the course's box, once.
    roads = len(net.overpass_calls)
    page = new_page(context, errors, base, 1280, 800, keep_offer=True)
    page.click("#draft-resume")
    page.wait_for_function("(() => { const t = document.getElementById('toast').textContent;"
                           " return t.includes('Tracé repris') && t.includes('4 points'); })()", timeout=30000)
    check(len(net.overpass_calls) == roads + 1, "nothing kept: the roads of the course's box are asked for once")
    check(page.evaluate("window.circuitEditor.prepareExport().then(o => o.track.hash)") == before, "and the circuit still has its hash")
    page.close()

    # Declined, the earlier drawing stays until a new one takes its place; erasing all forgets it.
    page = new_page(context, errors, base, 1280, 800, keep_offer=True)
    page.click("#draft-ignore")
    check(page.locator("#draft").is_hidden() and len(stored_draft(page)["waypoints"]) == 4, "« Ignorer » hides the offer and keeps the drawing")
    frame_and_load(page)
    click_latlon(page, *WAYPOINTS[0])
    page.wait_for_function("(JSON.parse(localStorage.getItem('circuit-editor.draft') || '{}').waypoints || []).length === 1")
    check(True, "a new drawing takes the place of the one declined")
    page.click("#clear")
    page.wait_for_function("localStorage.getItem('circuit-editor.draft') === null")
    check(True, "« Tout effacer » forgets the kept drawing")
    page.close()

    # The altitudes stay on the computer: the same course drawn again on a new visit,
    # with no drawing kept, asks Open-Meteo for nothing.
    page = new_page(context, errors, base, 1280, 800)
    heights = len(net.elevation_calls)
    frame_and_load(page)
    for lat, lon in WAYPOINTS:
        click_latlon(page, lat, lon)
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 4")
    page.click("#tabbtn-relief")
    page.wait_for_function("document.getElementById('relief-status').textContent.includes('Relief chargé')", timeout=30000)
    check(len(net.elevation_calls) == heights, "drawn again on a later visit: its altitudes come from this computer (%d requests)"
          % (len(net.elevation_calls) - heights))
    page.click("#clear")
    page.close()


def circuits(page):
    """The rows of « Mes circuits » as the page shows them: [name, detail]."""
    return page.evaluate("Array.from(document.querySelectorAll('#circuits li')).map(li => [li.querySelector('b').textContent,"
                         " li.querySelector('small').textContent.replace(/\\u00a0/g, ' ')])")


def library_run(context, net, errors, base, shots):
    print("Mes circuits: several drawings kept on the computer")
    net.overpass_down = set()
    page = new_page(context, errors, base, 1280, 800)
    answers = []                                   # what each « are you sure » is answered
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message.replace("\u00a0", " ")), d.accept() if answers.pop(0) else d.dismiss()))
    page.click("#tabbtn-send")
    for row in page.locator("#circuits .circuit-del").all():          # what the earlier runs exported
        answers.append(True)
        page.locator("#circuits .circuit-del").first.click()
        page.wait_for_function("document.getElementById('toast').textContent.includes('plus dans Mes circuits')")
        page.evaluate("document.getElementById('toast').textContent = ''")
    asked.clear()
    check(circuits(page) == [] and page.locator("#circuits-empty").is_visible() and page.locator("#keep").is_disabled(),
          "an empty list says so, and there is nothing to keep before a drawing exists")

    # A first circuit, kept by its button.
    frame_and_load(page)
    for lat, lon in WAYPOINTS:
        click_latlon(page, lat, lon)
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 4")
    page.click("#keep")
    page.wait_for_function("document.getElementById('toast').textContent.includes('Donnez un nom')")
    check(circuits(page) == [], "a circuit without a name is not kept, and the page says why")
    page.fill("#f-name", "Circuit A")
    page.click("#tabbtn-relief")
    page.wait_for_function("document.getElementById('relief-status').textContent.includes('Relief chargé')", timeout=30000)
    page.click("#tabbtn-send")
    page.click("#keep")
    page.wait_for_function("document.querySelectorAll('#circuits li').length === 1")
    rows = circuits(page)
    check(rows[0][0] == "Circuit A" and "de jeu" in rows[0][1] and "3 tours" in rows[0][1] and "gardé le" in rows[0][1],
          "« Garder ce circuit » puts it in the list: %s" % rows)
    hash_a = page.evaluate("window.circuitEditor.prepareExport().then(o => o.track.hash)")

    # A new circuit: nothing is asked, the first one is kept as it is.
    page.click("#new")
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 0")
    check(not asked and page.input_value("#f-name") == "" and page.input_value("#f-id") == "",
          "« Nouveau circuit » after keeping: no question, the drawing and the name are empty")
    page.wait_for_function("localStorage.getItem('circuit-editor.draft') === null")
    for lat, lon in WAYPOINTS[:3]:
        click_latlon(page, lat, lon)
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 3")
    page.click("#tabbtn-settings")
    page.fill("#f-name", "Circuit B")
    page.click("#tabbtn-send")
    with page.expect_download() as info:
        page.click("#download")
    info.value.path()
    page.wait_for_function("document.querySelectorAll('#circuits li').length === 2")
    check([r[0] for r in circuits(page)] == ["Circuit B", "Circuit A"], "a downloaded circuit is kept without being asked, the latest first")
    hash_b = page.evaluate("window.circuitEditor.prepareExport().then(o => o.track.hash)")

    # The drawing changed since it was kept: opening another one asks first.
    click_latlon(page, *WAYPOINTS[3])
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 4")
    answers.append(False)
    page.locator("#circuits .circuit-open").nth(1).click()
    page.wait_for_function("(n) => n === 1", arg=len(asked))
    check(len(asked) == 1 and "pas gardé" in asked[0] and "Circuit A" in asked[0]
          and page.input_value("#f-name") == "Circuit B" and page.evaluate("window.circuitEditor.state.waypoints.length") == 4,
          "a drawing changed since it was kept: the page asks, and « no » leaves everything (« %s »)" % (asked[0] if asked else ""))
    roads, heights = len(net.overpass_calls), len(net.elevation_calls)
    answers.append(True)
    page.locator("#circuits .circuit-open").nth(1).click()
    page.wait_for_function("(() => { const t = document.getElementById('toast').textContent; return t.includes('Circuit A') && t.includes('ouvert'); })()", timeout=30000)
    page.wait_for_function("document.getElementById('relief-status').textContent.includes('Relief chargé')", timeout=30000)
    again = page.evaluate("window.circuitEditor.prepareExport().then(o => o.track.hash)")
    check(again == hash_a and page.input_value("#f-name") == "Circuit A" and page.evaluate("window.circuitEditor.state.waypoints.length") == 4,
          "« yes » opens the other circuit as it was kept: same hash")
    check(len(net.overpass_calls) == roads and len(net.elevation_calls) == heights, "without asking for a road or an elevation")
    asked.clear()
    page.locator("#circuits .circuit-open").nth(0).click()
    page.wait_for_function("(() => { const t = document.getElementById('toast').textContent; return t.includes('Circuit B') && t.includes('ouvert'); })()", timeout=30000)
    check(not asked and page.evaluate("window.circuitEditor.prepareExport().then(o => o.track.hash)") == hash_b,
          "from a circuit that is kept to another: no question, and the downloaded one is back with its hash")
    page.close()

    # The list is on the computer: a later visit finds it. A circuit can be taken out.
    page = new_page(context, errors, base, 1280, 800)
    page.on("dialog", lambda d: d.accept())
    page.click("#tabbtn-send")
    page.wait_for_function("document.querySelectorAll('#circuits li').length === 2")
    check(True, "a later visit finds the two circuits")
    page.locator("#circuits .circuit-del").nth(0).click()
    page.wait_for_function("document.querySelectorAll('#circuits li').length === 1")
    check([r[0] for r in circuits(page)] == ["Circuit A"], "the bin takes one circuit out of the list")
    shot(page, shots, "desktop-circuits.png")
    page.close()


def photo_state(page):
    """The photos of the drawing and what the page shows of them."""
    return page.evaluate("""() => { const e = window.circuitEditor, q = (s) => Array.from(document.querySelectorAll(s));
        const text = (el) => el.textContent.replace(/\\u00a0/g, ' ');
        return { n: e.state.photos.length, waypoints: e.state.waypoints.length, tab: text(document.getElementById('tabbtn-photos')),
                 status: text(document.getElementById('photos-status')), refused: q('#photos-refused li').map(text),
                 rows: q('#photos li.photo').map(li => [text(li.querySelector('b')), text(li.querySelector('small:not(.look)')), li.className,
                                                        li.querySelector('select') ? li.querySelector('select').value : null,
                                                        li.querySelector('select') ? text(li.querySelector('select').options[0]) : null,
                                                        li.querySelector('small.look') ? text(li.querySelector('small.look')) : '']),
                 places: q('#photos li.place').map(text),
                 pins: q('.photo-pin').length, names: e.state.photos.map(p => p.name) }; }""")


def photos_run(context, net, errors, base, shots, tmp):
    print("Photos with their GPS position")
    net.overpass_down = set()
    fixtures = HERE / "fixtures"
    near, near2, far, nogps = (str(fixtures / n) for n in ("photo-near.jpg", "photo-near-2.jpg", "photo-far.jpg", "photo-no-gps.jpg"))
    png = pathlib.Path(tmp) / "capture.png"
    png.write_bytes(PNG_1X1)
    page = new_page(context, errors, base, 1280, 800)
    frame_and_load(page)
    page.click("#tabbtn-photos")

    for lat, lon in WAYPOINTS:
        click_latlon(page, lat, lon)
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 4")
    page.click("#tabbtn-settings")
    page.fill("#f-name", "Circuit aux photos")
    page.click("#tabbtn-photos")
    before = page.evaluate("window.circuitEditor.prepareExport().then(o => [o.track.hash, 'photos' in o.track])")

    # Five files at once: one near the course, one far, one without a position, one that is no JPEG, the first again.
    page.set_input_files("#photos-file", [near, far, nogps, str(png), near])
    page.wait_for_function("document.getElementById('photos-status').textContent.includes('lues')", timeout=30000)
    st = photo_state(page)
    check(st["n"] == 2 and st["names"] == ["photo-near.jpg", "photo-far.jpg"] and "5 photos lues : 2 acceptées, 3 refusées" in st["status"],
          "five files: the two with a position are taken (« %s »)" % st["status"])
    why = " | ".join(st["refused"])
    check(len(st["refused"]) == 3 and "photo-no-gps.jpg : pas de position GPS" in why and "capture.png : ce n'est ni un JPEG ni un HEIC" in why
          and "photo-near.jpg : déjà dans le circuit" in why,
          "the three others are refused, each with its reason: %s" % why)
    check(st["waypoints"] == 5 and "1 point de passage ajouté" in st["status"], "the place near the course became a waypoint of it: 5 waypoints")
    check("1 photo est à plus de 100 m du tracé : en rouge sur la carte" in st["status"] and st["rows"][1][0] == "photo-far.jpg" and st["rows"][1][2] == "photo out"
          and re.search(r"^à 1\W175 m du parcours : elle ne sera pas dans le fichier$", st["rows"][1][1]),
          "the one taken 1.2 km away stays, in red, out of the file, for the course to be brought to it: « %s »" % st["rows"][1][1])
    check(st["rows"][0][0] == "photo-near.jpg" and re.search(r"prise (19|20|21|22) m à gauche de la route", st["rows"][0][1]) and st["tab"] == "Photos2" and st["pins"] == 2,
          "it is listed with its place, counted on the tab and pinned on the map: %s" % st["rows"])
    check(len(st["places"]) == 1 and re.match(r"Lieu 1 · à [0-9 ,]+ (m|km) du départ$", st["places"][0]) and st["rows"][0][3] == "" and st["rows"][0][4] == "Selon l'ordre : devant",
          "alone at its place, it shows the road ahead, by its order: %s, « %s »" % (st["places"], st["rows"][0][4]))
    # Its compass said 214.5°: the page warns only when that is not the way the view given looks.
    look = page.evaluate("(() => { const f = window.circuitEditor.current.result.photos[0]; return [f.look, window.CircuitCore.viewOfLook(f.look), f.view]; })()")
    check(isinstance(look[0], int) and (st["rows"][0][5] != "") == (look[1] != look[2]) and (look[1] == look[2] or "D'après la boussole" in st["rows"][0][5]),
          "the camera looked %+d° from the road ahead (%s): « %s »" % (look[0], look[1], st["rows"][0][5] or "no warning"))
    shot(page, shots, "desktop-photos.png")
    out = page.evaluate("""() => window.circuitEditor.prepareExport().then(o => { const p = o.track.photos || [];
        return { n: p.length, first: p[0] && { name: p[0].name, lat: p[0].lat, lon: p[0].lon, ele: p[0].ele, taken: p[0].taken, bearing: p[0].bearing,
                 side: p[0].side, off: p[0].offset_m * o.track.scale, w: p[0].w, h: p[0].h, jpeg: p[0].image.startsWith('data:image/jpeg;base64,/9j/'),
                 size: p[0].image.length, point: p[0].point, points: o.track.points.length }, check: window.CircuitCore.checkTrack(o.track).ok,
                 route: window.circuitEditor.current.route.ok }; })""")
    f = out["first"]
    check(out["n"] == 1 and out["check"] and f["name"] == "photo-near.jpg" and abs(f["lat"] - 13.416314) < 1e-6 and abs(f["lon"] - 103.853748) < 1e-6
          and f["ele"] == 23.4 and f["taken"] == "2026-11-25T17:26:46" and f["bearing"] == 214.5,
          "the file carries the photo with what its metadata said: place, altitude, date, direction")
    check(f["side"] == "left" and abs(f["off"] - 20) < 4 and 0 <= f["point"] < f["points"], "at its place beside the course: %.0f m to the left" % f["off"])
    check(f["jpeg"] and (f["w"], f["h"]) == (160, 120) and f["size"] < 400000, "its image is a JPEG of %d x %d written in the file" % (f["w"], f["h"]))
    check(before[1] is False, "a circuit without photos had no photos field")

    # Undo takes the import back, redo brings it again.
    page.keyboard.press("Control+z")
    page.wait_for_function("window.circuitEditor.state.photos.length === 0 && window.circuitEditor.state.waypoints.length === 4")
    page.keyboard.press("Control+y")
    page.wait_for_function("window.circuitEditor.state.photos.length === 2 && window.circuitEditor.state.waypoints.length === 5")
    check(True, "« Annuler » undoes the import, photos and waypoint together; « Rétablir » brings them back")
    # The far one goes to the bin.
    page.locator("#photos li.photo").nth(1).locator(".btn.icon").click()
    page.wait_for_function("window.circuitEditor.state.photos.length === 1")

    # The distance allowed is a setting: tightened, the photo is left out of the file, and the page says so.
    page.fill("#f-photo-max", "10")
    page.dispatch_event("#f-photo-max", "change")
    page.wait_for_function("document.querySelector('#photos li.photo').className === 'photo out'")
    st = photo_state(page)
    page.click("#tabbtn-trace")
    notes = page.inner_text("#messages").replace("\u00a0", " ")
    left_out = page.evaluate("window.circuitEditor.prepareExport().then(o => 'photos' in o.track)")
    check("ne sera pas dans le fichier" in st["rows"][0][1] and "photo-near.jpg" in notes and left_out is False,
          "10 m allowed: the photo at 20 m is left out of the file, and the page warns (« %s »)" % st["rows"][0][1])
    page.click("#tabbtn-photos")
    page.fill("#f-photo-max", "100")
    page.dispatch_event("#f-photo-max", "change")
    page.wait_for_function("document.querySelector('#photos li.photo').className === 'photo'")

    # A second photo, dropped on the map.
    data = base64.b64encode(pathlib.Path(near2).read_bytes()).decode("ascii")
    page.evaluate("""(b64) => { const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0)), dt = new DataTransfer();
        dt.items.add(new File([bytes], 'photo-near-2.jpg', { type: 'image/jpeg' }));
        const app = document.getElementById('app');
        app.dispatchEvent(new DragEvent('dragenter', { dataTransfer: dt, bubbles: true, cancelable: true }));
        app.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true })); }""", data)
    page.wait_for_function("window.circuitEditor.state.photos.length === 2", timeout=30000)
    st = photo_state(page)
    check(st["waypoints"] == 6 and st["pins"] == 2 and st["tab"] == "Photos2" and "1 photo lue : 1 acceptée, 0 refusée" in st["status"],
          "a photo dropped on the page is imported the same way: %s" % st["status"])
    kept = page.evaluate("window.circuitEditor.prepareExport().then(o => [o.track.hash, o.track.photos.map(p => p.name + '@' + p.point + p.side)])")
    page.wait_for_function("(localStorage.getItem('circuit-editor.draft') || '').includes('photo-near-2.jpg')")
    draft = stored_draft(page)
    check(len(draft["photos"]) == 2 and "base64" not in json.dumps(draft), "the kept drawing names its two photos and carries no image")
    page.click("#tabbtn-send")
    with page.expect_download() as info:
        page.click("#download")
    target = pathlib.Path(tmp) / info.value.suggested_filename
    info.value.save_as(str(target))
    node = shutil.which("node")
    if node:
        res = subprocess.run([node, str(HERE / "validate.mjs"), str(target)], capture_output=True, text=True)
        check(res.returncode == 0, "the downloaded file with photos fits the schema and the rules: %s" % (res.stdout.strip() or res.stderr.strip())[-90:])
    page.close()

    # A later visit: the photos come back with the drawing, images included.
    page = new_page(context, errors, base, 1280, 800, keep_offer=True)
    page.click("#draft-resume")
    page.wait_for_function("document.getElementById('toast').textContent.includes('Tracé repris')", timeout=30000)
    again = page.evaluate("window.circuitEditor.prepareExport().then(o => [o.track.hash, o.track.photos.map(p => p.name + '@' + p.point + p.side)])")
    check(again == kept and photo_state(page)["pins"] == 2, "« Reprendre »: the two photos are back at their places, same circuit")

    # From the file: a new circuit, then « Ouvrir… ».
    page.on("dialog", lambda d: d.accept())
    page.click("#tabbtn-send")
    page.click("#new")
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 0 && window.circuitEditor.state.photos.length === 0")
    page.set_input_files("#open-file", str(target))
    page.wait_for_function("document.getElementById('export-status').textContent.includes('recalculé')", timeout=30000)
    opened = page.evaluate("window.circuitEditor.prepareExport().then(o => [o.track.hash, o.track.photos.map(p => p.name + '@' + p.point + p.side)])")
    check(opened == kept, "« Ouvrir… » reads the photos back from the file: same circuit, same photos at the same places")

    # A photo taken out: its waypoint stays.
    page.click("#tabbtn-photos")
    page.locator("#photos .btn.icon").first.click()
    page.wait_for_function("window.circuitEditor.state.photos.length === 1")
    st = photo_state(page)
    check(st["names"] == ["photo-near-2.jpg"] and st["waypoints"] == 6 and st["pins"] == 1, "the bin takes a photo out of the circuit; its waypoint stays")

    # An album downloaded from Google Photos: a zip, read as it is. In it, the
    # two photos again (one is still in the circuit), a PNG, a folder, and a
    # copy of the first photo under another name.
    page.set_input_files("#photos-file", str(fixtures / "photos-album.zip"))
    page.wait_for_function("document.getElementById('photos-status').textContent.includes('lues')", timeout=30000)
    st = photo_state(page)
    why = " | ".join(st["refused"])
    check(st["n"] == 3 and "4 photos lues : 2 acceptées, 2 refusées" in st["status"] and "photo-near-2.jpg : déjà dans le circuit" in why
          and "capture.png : ce n'est ni un JPEG ni un HEIC" in why and st["waypoints"] == 6,
          "a zip archive gives its photos: 2 taken, the folder skipped, a PNG and a photo already there refused, no new waypoint (« %s »)" % st["status"])
    rows = [(r[0], r[4]) for r in st["rows"]]
    check(len(st["places"]) == 2 and rows == [("photo-near.jpg", "Selon l'ordre : devant"), ("Été à Kep.jpg", "Selon l'ordre : à gauche"),
                                              ("photo-near-2.jpg", "Selon l'ordre : devant")],
          "two photos at one place: the first taken shows the road ahead, the next the left side: %s" % rows)
    shot(page, shots, "desktop-photos-places.png")

    # The view chosen by hand: the other photo of the place takes the next one, and « Annuler » takes the choice back.
    page.locator("#photos li.photo").nth(1).locator("select").select_option("front")
    page.wait_for_function("document.querySelectorAll('#photos li.photo select')[0].value === 'front'")
    views = page.evaluate("window.circuitEditor.prepareExport().then(o => o.track.photos.map(p => [p.spot, p.view, p.name]))")
    check(views == [[1, "front", "Été à Kep.jpg"], [1, "left", "photo-near.jpg"], [2, "front", "photo-near-2.jpg"]],
          "« Devant » chosen for the second photo: the file goes place by place, the road ahead first: %s" % views)
    page.wait_for_function("(localStorage.getItem('circuit-editor.draft') || '').includes('\"view\":\"front\"')")
    check(True, "the view chosen is kept with the drawing")
    page.click("#undo")
    page.wait_for_function("window.circuitEditor.state.photos.every(p => !p.view)")
    check(photo_state(page)["rows"][0][0] == "photo-near.jpg", "« Annuler » takes the choice back")

    # A photo of a monument: « Monument » places a stand-in where it was taken and the editor remembers it on this
    # computer; taken off the circuit it stays off; once modelled (a line of landmarks.js) the model takes its place.
    pending = "window.circuitEditor.state.objects.filter(o => o.kind === 'monument_pending')"
    n_objects = page.evaluate("window.circuitEditor.state.objects.length")
    page.evaluate("""() => { if (window.__toasts) return; window.__toasts = []; new MutationObserver(() => window.__toasts.push(document.getElementById('toast').textContent))
      .observe(document.getElementById('toast'), { childList: true, subtree: true, characterData: true }); }""")
    page.locator("#photos li.photo").nth(2).locator("select").select_option("monument")
    page.wait_for_function(pending + ".length === 1")
    mon = page.evaluate("""() => { const t = (s) => Array.from(document.querySelectorAll(s)).map(e => e.textContent.replace(/\\u00a0/g, ' '));
        return { marked: JSON.parse(localStorage.getItem('circuit-editor.monuments') || '[]').map(m => [m.id.slice(0, 6), m.kind, m.photo]),
                 toasts: window.__toasts.slice(-2), list: t('#monuments li'), status: t('#monuments-status')[0], line: t('#photos small.mon') }; }""")
    check(mon["marked"] == [["photo:", "monument_pending", "photo-near-2.jpg"]] and any("en attente de son modèle" in x for x in mon["toasts"])
          and len(mon["list"]) == 1 and "à modéliser" in mon["list"][0] and "dont 1 à modéliser" in mon["status"]
          and mon["line"] == ["Monument à modéliser : posé en attente de son modèle."],
          "« Monument » on a photo: a stand-in placed there, remembered on this computer, listed near the course (%s)" % mon["status"])
    look = page.evaluate("""() => [document.querySelectorAll('.leaflet-objects-pane .mmark.pending .mtag').length,
        document.querySelectorAll('.photo-pin.mon').length, document.querySelectorAll('.leaflet-monuments-pane .mmark:not(.pending)').length]""")
    check(look[0] == 1 and look[1] == 1 and look[2] >= 1,
          "on the map: the stand-in framed as a monument with its name, the photo linked to it, the modelled statue of Kampot shown where it stands (%s)" % look)
    views = page.evaluate("window.circuitEditor.prepareExport().then(o => [o.track.photos.map(p => p.view), o.track.objects.items.map(i => i[0])])")
    check("monument" in views[0] and "monument_pending" in views[1], "the file says which photo shows a monument, and holds its stand-in: %s" % views)
    title = page.evaluate("(() => { const e = (window.CIRCUIT_OBJECTS || {objects: []}).objects.find(o => o.id === 'monument_pending'); return e ? e.n : 'monument_pending'; })()")
    page.evaluate("(at) => { window.circuitEditor.map.setView([at.lat, at.lon], 19, { animate: false }); }", page.evaluate(pending + "[0]"))
    page.locator(".leaflet-marker-icon[title=\"%s\"]" % title).click(button="right")
    page.wait_for_function(pending + ".length === 0")
    page.wait_for_function("window.circuitEditor.state.monumentsOff.length === 1")
    off = page.evaluate("window.circuitEditor.prepareExport().then(o => o.track.editor.monuments_off)")
    check(len(off) == 1 and off[0].startswith("photo:") and "retiré de ce circuit" in page.inner_text("#monuments"),
          "a right click takes it off this circuit, and it stays off (editor.monuments_off = %s)" % off)
    page.locator("#monuments .btn", has_text="Remettre").click()
    page.wait_for_function(pending + ".length === 1")
    check(page.evaluate("window.circuitEditor.state.monumentsOff.length") == 0, "« Remettre » puts it back")
    at = page.evaluate(pending + "[0]")
    page.evaluate("""(at) => { window.CIRCUIT_LANDMARKS.items.push({ id: 'e2e-monument', kind: 'pagoda', lat: at.lat + 0.0001, lon: at.lon, heading: 90, size: 1 });
        window.circuitEditor.refresh(); }""", at)
    page.wait_for_function(pending + ".length === 0")
    # The model stands 11 m from where the photo was taken, on the road: the pagoda is stood beside the carriageway.
    got = page.evaluate("""(at) => window.circuitEditor.state.objects.filter(o => o.kind === 'pagoda').map(o => [o.heading, window.CircuitCore.distance(o.lat, o.lon, at.lat + 0.0001, at.lon)])
        .filter(q => q[1] <= window.CircuitCore.MONUMENT_SAME_M)""", at)
    page.locator(".photo-pin.mon").first.click()
    page.wait_for_selector(".leaflet-popup .mon-pop .model")
    model = page.inner_text(".leaflet-popup .mon-pop .model").replace("\u00a0", " ")
    check(model.startswith("Modèle : "), "the photo's popup shows the model of the monument it shows (« %s »)" % model)
    page.evaluate("() => { window.circuitEditor.map.closePopup(); }")
    check(len(got) == 1 and got[0][0] == 90 and got[0][1] <= 45.5 and any("Monument connu posé" in x for x in page.evaluate("window.__toasts.slice(-1)")),
          "modelled since: the stand-in is swapped for the model, at the model's heading, beside the road when the road of the game would run over its place (%s m from it)"
          % (round(got[0][1], 1) if got else "?"))
    page.evaluate("""(at) => { const e = window.circuitEditor, C = window.CircuitCore; window.CIRCUIT_LANDMARKS.items.pop();
        e.state.objects = e.state.objects.filter(o => !(o.kind === 'pagoda' && C.distance(o.lat, o.lon, at.lat + 0.0001, at.lon) <= C.MONUMENT_SAME_M)); }""", at)
    page.locator("#photos li.photo").nth(2).locator("select").select_option("")
    page.wait_for_function("window.circuitEditor.state.objects.length === %d" % n_objects)
    check(page.evaluate("localStorage.getItem('circuit-editor.monuments')") is None, "the photo no longer a monument: forgotten")

    # The owner's library of photos (geomedia, shared with phlov's editor): the browser's private file system
    # stands for the folder phlov-footage. A photo of the library near the course is taken with its item; a
    # photo imported from the disk is filed in the library; « publiable » is written back to its item.
    n_photos = page.evaluate("window.circuitEditor.state.photos.length")
    at = page.evaluate("(() => { const p = window.circuitEditor.state.photos.find(q => q.name === 'photo-near.jpg'); return [p.lat, p.lon]; })()")
    # Objects modelled from a photo have a category of their own; any object can be asked to be improved,
    # with photos: kept on this computer while the library is closed, moved into it once it opens.
    page.click("#tabbtn-objects")
    page.select_option("#obj-group", "@photo")
    tiles = page.evaluate("Array.from(document.querySelectorAll('#obj-lib .otile')).map(b => b.dataset.kind)")
    badge = page.locator("#obj-lib li .ophoto").count()
    check(tiles == ["kampot_equestrian_statue"] and badge == 1, "« D'après photo »: the objects modelled from a photo, marked on their tile: %s" % tiles)
    page.locator("#obj-lib li .oimp").first.click()
    page.wait_for_selector("#req-veil:not([hidden])")
    page.fill("#req-text", "Le cheval est trop court.")
    page.locator("#req-photos input").first.check()
    page.click("#req-save")
    page.wait_for_function("window.circuitEditor.requests.list.length === 1")
    local = page.evaluate("JSON.parse(localStorage.getItem('circuit-editor.requests') || '[]').map(r => [r.object, r.text, r.photos.length, !!r.photos[0].image])")
    check(local == [["kampot_equestrian_statue", "Le cheval est trop court.", 1, True]] and "En attente" in page.inner_text("#requests"),
          "« Améliorer… »: the request with its text and a photo of the circuit, kept on this computer: %s" % local)
    page.select_option("#obj-group", "")
    page.click("#tabbtn-photos")
    page.evaluate("""async ([b64, lat, lon]) => {
        const root = await navigator.storage.getDirectory();
        for await (const [n] of root.entries()) await root.removeEntry(n, { recursive: true });
        const dir = async (d, parts) => { for (const p of parts) d = await d.getDirectoryHandle(p, { create: true }); return d; };
        const put = async (d, name, data) => { const w = await (await d.getFileHandle(name, { create: true })).createWritable(); await w.write(data); await w.close(); };
        await put(await dir(root, ['geomedia', 'photos', '2026-12-01']), 'lib.jpg', Uint8Array.from(atob(b64), c => c.charCodeAt(0)));
        const items = await dir(root, ['geomedia', 'items']);
        await put(items, 'aaaaaaaaaaaaaaaa.json', JSON.stringify({ v: 1, id: 'aaaaaaaaaaaaaaaa', kind: 'photo', file: 'geomedia/photos/2026-12-01/lib.jpg',
            name: 'lib.jpg', lat: lat, lon: lon, taken: '2026-12-01T09:00:00', publish: true, monument: null, by: 'phlov', extra: 'kept' }));
        await put(items, 'bbbbbbbbbbbbbbbb.json', JSON.stringify({ v: 1, id: 'bbbbbbbbbbbbbbbb', kind: 'video', name: 'ride', publish: true,
            track: [[0, lat, lon], [2, lat + 0.001, lon]] }));
        await window.circuitEditor.useGeomedia(root); }""", [base64.b64encode(pathlib.Path(near).read_bytes()).decode("ascii"), at[0], at[1]])
    page.wait_for_function("document.getElementById('geo-status').textContent.replace(/\u00a0/g, ' ').includes('photos : 1, vidéos : 1')")
    page.wait_for_function("window.circuitEditor.requests.list.length === 1 && window.circuitEditor.requests.list[0].where === 'geomedia'")
    moved = page.evaluate("""async () => { const d = await (await (await navigator.storage.getDirectory()).getDirectoryHandle('geomedia')).getDirectoryHandle('requests');
        const names = []; for await (const [n] of d.entries()) names.push(n); return [names.length, localStorage.getItem('circuit-editor.requests')]; }""")
    check(moved == [1, None], "the library opened: the request kept on this computer moves into it (geomedia/requests): %s" % moved)
    page.click("#tabbtn-objects")
    page.locator("#requests .btn", has_text="Retirer").click()
    page.wait_for_function("window.circuitEditor.requests.list.length === 0")
    check(True, "an open request can be taken back")
    page.click("#tabbtn-photos")
    geo = page.evaluate("[document.getElementById('geo-status').textContent.replace(/\\u00a0/g, ' '), document.querySelectorAll('.leaflet-geomedia-pane path').length]")
    check("près du tracé et pas encore prises : 1" in geo[0] and geo[1] == 2,
          "the library opened: its photo and its video's track on the map, one photo near the course (« %s »)" % geo[0])
    page.click("#geo-near")
    page.wait_for_function("window.circuitEditor.state.photos.some(p => p.name === 'lib.jpg')", timeout=30000)
    lib = page.evaluate("window.circuitEditor.state.photos.find(p => p.name === 'lib.jpg')")
    check(lib.get("media") == "aaaaaaaaaaaaaaaa" and lib.get("publish") is True, "« Prendre les photos près du tracé »: the photo comes with its item and its « publiable »")
    copy = pathlib.Path(tmp) / "copie.jpg"
    copy.write_bytes(pathlib.Path(near).read_bytes())
    page.set_input_files("#photos-file", str(copy))
    page.wait_for_function("window.circuitEditor.state.photos.some(p => p.name === 'copie.jpg' && p.media)", timeout=30000)
    filed = page.evaluate("""async () => { const root = await navigator.storage.getDirectory(), g = await root.getDirectoryHandle('geomedia');
        const ph = window.circuitEditor.state.photos.find(p => p.name === 'copie.jpg');
        const item = JSON.parse(await (await (await (await g.getDirectoryHandle('items')).getFileHandle(ph.media + '.json')).getFile()).text());
        const file = await (await (await (await g.getDirectoryHandle('photos')).getDirectoryHandle('2026-11-25')).getFileHandle('copie.jpg')).getFile();
        return [item.file, item.by, item.publish, file.size, ph.publish === true]; }""")
    check(filed[:3] == ["geomedia/photos/2026-11-25/copie.jpg", "circuit-editor", False] and filed[3] == copy.stat().st_size and not filed[4],
          "a photo imported from the disk is filed in the library (original and item), not publiable: %s" % filed[:3])
    page.locator("#photos li.photo", has_text="lib.jpg").locator("label.pub input").uncheck()
    page.wait_for_function("window.circuitEditor.state.photos.find(p => p.name === 'lib.jpg').publish !== true")
    page.locator("#photos li.photo", has_text="copie.jpg").locator("label.pub input").check()
    page.wait_for_function("window.circuitEditor.state.photos.find(p => p.name === 'copie.jpg').publish === true")
    back = page.evaluate("""async () => { const items = await (await (await navigator.storage.getDirectory()).getDirectoryHandle('geomedia')).getDirectoryHandle('items');
        for (let i = 0; i < 50; i++) { const it = JSON.parse(await (await (await items.getFileHandle('aaaaaaaaaaaaaaaa.json')).getFile()).text());
          if (it.publish === false) return [it.publish, it.extra, it.by]; await new Promise(r => setTimeout(r, 100)); } return null; }""")
    check(back == [False, "kept", "phlov"], "« publiable » unticked is written back to the item, its other fields kept: %s" % back)
    pub = page.evaluate("""window.circuitEditor.prepareExport().then(o => [o.track.photos.filter(p => p.publish).map(p => p.name),
        o.track.photos.filter(p => p.media).map(p => p.name).sort()])""")
    check(pub == [["copie.jpg"], ["copie.jpg", "lib.jpg"]], "the file says which photos are publiable and their items: %s" % pub)
    for _ in range(4):
        page.click("#undo")
    page.wait_for_function("window.circuitEditor.state.photos.length === %d" % n_photos)
    page.click("#geo-close")
    page.wait_for_function("window.circuitEditor.geomedia.state === 'none'")
    check(page.locator("#geo-open").is_visible(), "the library closed: « Ouvrir la médiathèque… » again")

    # A photo of a phone's size: 1600 x 1200, drawn in the page, with the GPS block of photo-near-2.jpg.
    raw = pathlib.Path(near2).read_bytes()
    seg = raw.index(b"\xff\xe1")
    app1 = raw[seg:seg + 2 + int.from_bytes(raw[seg + 2:seg + 4], "big")]
    page.evaluate("""async (b64) => { const app1 = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
        const cv = document.createElement('canvas'); cv.width = 1600; cv.height = 1200;
        const g = cv.getContext('2d'); g.fillStyle = '#6a8'; g.fillRect(0, 0, 1600, 1200); g.fillStyle = '#c84'; g.fillRect(0, 700, 1600, 500);
        const jpeg = new Uint8Array(await (await new Promise(r => cv.toBlob(r, 'image/jpeg', 0.9))).arrayBuffer());
        const bytes = new Uint8Array(jpeg.length + app1.length);
        bytes.set(jpeg.subarray(0, 2)); bytes.set(app1, 2); bytes.set(jpeg.subarray(2), 2 + app1.length);
        const dt = new DataTransfer(); dt.items.add(new File([bytes], 'grande.jpg', { type: 'image/jpeg' }));
        const app = document.getElementById('app');
        app.dispatchEvent(new DragEvent('dragenter', { dataTransfer: dt, bubbles: true, cancelable: true }));
        app.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true })); }""", base64.b64encode(app1).decode("ascii"))
    page.wait_for_function("window.circuitEditor.state.photos.length === 4", timeout=30000)
    big = page.evaluate("(() => { const p = window.circuitEditor.state.photos[3]; return [p.w, p.h, p.image.length]; })()")
    st = photo_state(page)
    check(net.libheif_calls == 0, "no HEIC so far: the HEIC decoder was not loaded")
    check(big[0] == 320 and big[1] == 240 and big[2] < 40000 and [r[4] for r in st["rows"] if r[0] == "grande.jpg"] == ["Selon l'ordre : à gauche"],
          "a 1600 x 1200 photo is kept at %d x %d (%d characters), and at a place already shown it is the left side" % (big[0], big[1], big[2]))

    # HEIC, the photos of Samsung and iPhone phones: as a phone writes them (metadata first) and as an
    # album downloaded from Google Photos lays them out (metadata after the picture). Same picture as photo-near-2.jpg.
    page.set_input_files("#photos-file", [str(fixtures / "photo-near-2.heic"), str(fixtures / "photo-near-2-late.heic")])
    page.wait_for_function("document.getElementById('photos-status').textContent.includes('lues')", timeout=60000)
    st = photo_state(page)
    heics = page.evaluate("""async () => { const ps = window.circuitEditor.state.photos, load = (src) => new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = src; });
        const pixels = async (src) => { const i = await load(src), c = document.createElement('canvas'); c.width = 160; c.height = 120;
          const g = c.getContext('2d'); g.drawImage(i, 0, 0, 160, 120); return g.getImageData(0, 0, 160, 120).data; };
        const ref = await pixels(ps.find(p => p.name === 'photo-near-2.jpg').image);
        return Promise.all(ps.filter(p => /heic$/.test(p.name)).map(async p => { const d = await pixels(p.image); let sum = 0;
          for (let k = 0; k < d.length; k += 4) sum += Math.abs(d[k] - ref[k]) + Math.abs(d[k + 1] - ref[k + 1]) + Math.abs(d[k + 2] - ref[k + 2]);
          return [p.name, p.w, p.h, Math.round(sum / (d.length / 4) / 3), Math.round(p.lat * 1e6) / 1e6, p.taken]; })); }""")
    check("2 photos lues : 2 acceptées, 0 refusée" in st["status"] and net.libheif_calls == 1,
          "two HEIC photos are read, and the decoder is loaded once for both (« %s »)" % st["status"])
    check(len(heics) == 2 and all(h[1:3] == [160, 120] and h[3] < 25 and h[4] == 13.413798 and h[5] == "2026-11-25T17:41:02" for h in heics),
          "each is decoded to the picture of the JPEG it was made from (mean difference per channel: %s), with its position and date" % [h[3] for h in heics])

    page.click("#clear")
    page.wait_for_function("window.circuitEditor.state.photos.length === 0 && window.circuitEditor.state.waypoints.length === 0")
    check(True, "« Tout effacer » erases the photos with the drawing")
    page.close()


def photos_first_run(context, net, errors, base, shots):
    print("Photos first, no course yet")
    net.overpass_down = set()
    page = new_page(context, errors, base, 1280, 800)
    forget_roads(page)
    page.click("#tabbtn-photos")
    calls = len(net.overpass_calls)
    # An album downloaded from Google Photos, given before anything else: the map goes to the photos,
    # the roads around them are loaded, and a course is drawn through their places in the order taken.
    page.set_input_files("#photos-file", str(HERE / "fixtures" / "photos-album.zip"))
    page.wait_for_function("document.getElementById('photos-status').textContent.includes('Tracé proposé')", timeout=60000)
    st = photo_state(page)
    info = page.evaluate("""(() => { const e = window.circuitEditor, c = e.map.getCenter();
        return { route: !!(e.current.route && e.current.route.ok), centre: [c.lat, c.lng], kind: e.state.kind,
                 wps: e.state.waypoints.map(w => [w.lat, w.lon]) }; })()""")
    check(st["n"] == 3 and len(st["places"]) == 2 and st["waypoints"] == 2 and info["route"] and len(net.overpass_calls) == calls + 1,
          "photos first: 3 photos at 2 places, the roads around them loaded (one request), a course through both places: %s" % st["status"])
    near1, near2 = PHOTO_FIXTURE_PLACES
    d = lambda a, b: math.hypot((a[0] - b[0]) * 110600, (a[1] - b[1]) * 108300)
    check(d(info["wps"][0], near1) < 40 and d(info["wps"][1], near2) < 40,
          "the waypoints are on the roads nearest the places, in the order the photos were taken (%.0f m, %.0f m)" % (d(info["wps"][0], near1), d(info["wps"][1], near2)))
    check(13.40 < info["centre"][0] < 13.42 and 103.84 < info["centre"][1] < 103.87, "the map shows where they were taken")
    check("adaptez-le" in st["status"] and all(r[2] == "photo" for r in st["rows"]), "every photo is near the course drawn, and the page says the course is to be adapted")
    shot(page, shots, "desktop-photos-first.png")
    # One « Annuler » takes back the photos and the course they made.
    page.click("#undo")
    page.wait_for_function("window.circuitEditor.state.photos.length === 0 && window.circuitEditor.state.waypoints.length === 0")
    check(True, "« Annuler » takes back the photos and the course they made; the roads stay loaded")
    page.close()


def relief_wait_run(context, net, errors, base, shots):
    print("Relief, the minute's allowance used up")
    net.overpass_down = set()
    net.elevation_429, net.elevation_retry_after = 1, "3"
    page = new_page(context, errors, base, 1280, 800)
    forget_elevations(page)
    page.evaluate("(pts) => window.circuitEditor.map.fitBounds(pts, { padding: [170, 170], animate: false })", [list(w) for w in WAYPOINTS])
    page.wait_for_function("document.getElementById('load-roads').textContent.includes('Charger')")
    page.click("#load-roads")
    page.wait_for_function("window.circuitEditor.graph.ways.length > 0", timeout=20000)
    page.click("#tabbtn-relief")
    for lat, lon in WAYPOINTS:
        click_latlon(page, lat, lon)
    # The refusal carries the delay: the page says what it waits for, and for how long.
    page.wait_for_function("document.getElementById('relief-status').textContent.includes('la suite dans 3 s')", timeout=20000)
    said = page.inner_text("#relief-status").replace("\u00a0", " ")
    check("points demandés à Open-Meteo" in said and "600 par minute" in said,
          "Open-Meteo answers 429: the count stays on screen with the wait (« %s »)" % said)
    shot(page, shots, "desktop-relief-wait.png")
    page.wait_for_function("document.getElementById('relief-status').textContent.includes('Relief chargé')", timeout=30000)
    check(net.elevation_429 == 0, "then the relief is asked again and arrives")
    net.elevation_retry_after = "1"
    page.close()


def ab_run(context, net, errors, base, shots):
    """« Spéciale entre deux lieux »: two places typed as coordinates, the roads loaded
    along the line between them, both points on the road, the stage routed, one undo."""
    print("Stage between two places")
    page = new_page(context, errors, base, 1280, 800)
    forget_roads(page)
    overpass, nominatim = len(net.overpass_calls), len(net.nominatim_calls)
    page.click("#tabbtn-trace")
    page.click("#ab-box summary")
    page.click("#ab-go")
    check("départ et une arrivée" in page.inner_text("#ab-status"), "two places: asks for both before anything")
    a, b = WAYPOINTS[0], WAYPOINTS[2]
    page.fill("#ab-from", "%.6f, %.6f" % a)
    page.fill("#ab-to", "%.6f %.6f" % b)
    page.press("#ab-to", "Enter")
    page.wait_for_function("document.getElementById('ab-status').textContent.includes('Spéciale tracée')", timeout=30000)
    check(page.evaluate("document.getElementById('ab-box').open") is False, "two places: the box closes once the stage is drawn, its figures show")
    st = page.evaluate("""(() => { const e = window.circuitEditor, rt = e.current.route;
      return { kind: e.state.kind, wps: e.state.waypoints.map(w => [w.lat, w.lon]), ok: !!(rt && rt.ok), len: rt ? rt.length : 0,
               name: document.getElementById('f-name').value }; })()""")
    near = all(math.hypot((w[0] - p[0]) * 111320, (w[1] - p[1]) * 111320 * math.cos(math.radians(p[0]))) < 60
               for w, p in zip(st["wps"], [a, b]))
    check(st["kind"] == "stage" and len(st["wps"]) == 2 and near and st["ok"] and st["len"] > 300,
          "two places: a stage from the first to the second on the roads (%d m)" % st["len"])
    check(len(net.nominatim_calls) == nominatim and len(net.overpass_calls) > overpass,
          "two places: coordinates need no search; the roads between them are loaded")
    want = "Lieu %s → Lieu %s" % (("%.6f" % a[0])[:7], ("%.6f" % b[0])[:7])
    check(st["name"] == want and getattr(net, "reverse_calls", 0) == 2,
          "two places given as coordinates: named after what the map has there (%s)" % st["name"])
    page.click("#undo")
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 0")
    check(True, "two places: one « Annuler » takes the stage away")
    page.close()


# The sample loop of Angkor as a recorded track: the route through its waypoints,
# a fix every ~10 m with a few metres of error, and 120 m walked back and forth
# along the way (an out and back the editor must leave out). Made by the core under Node.
GPS_TRACK_JS = r"""
import { loadCore, graphOf, SMALL_FIXTURE, SAMPLES, routeThrough } from './helpers.mjs';
const C = loadCore(), g = graphOf(SMALL_FIXTURE), all = C.DEFAULT_ALLOWED.slice();
const { route } = routeThrough(g, SAMPLES.loop.waypoints, 'loop', all);
const L = route.line, lat = [], lon = [];
let s = 9;
const rnd = () => ((s = (s * 1103515245 + 12345) % 2147483648) / 2147483648 - 0.5) * 8 / 111000;
for (let i = 0; i + 1 < L.lat.length; i++) {
  const n = Math.max(1, Math.round(C.distance(L.lat[i], L.lon[i], L.lat[i + 1], L.lon[i + 1]) / 10));
  for (let k = 0; k < n; k++) { lat.push(L.lat[i] + (L.lat[i + 1] - L.lat[i]) * k / n + rnd()); lon.push(L.lon[i] + (L.lon[i + 1] - L.lon[i]) * k / n + rnd()); }
}
const at = Math.floor(lat.length / 2), back = lat.slice(at - 12, at).reverse(), backLon = lon.slice(at - 12, at).reverse();
const fwd = lat.slice(at - 12, at), fwdLon = lon.slice(at - 12, at);
const tLat = lat.slice(0, at).concat(back, fwd, lat.slice(at)), tLon = lon.slice(0, at).concat(backLon, fwdLon, lon.slice(at));
console.log(JSON.stringify({ lat: tLat, lon: tLon, length: route.length }));
"""


def gps_run(context, net, errors, base, shots, tmp):
    """« Ouvrir un tracé GPS… »: a GPX of the sample loop (with an out and back), the roads
    loaded round it, the course laid on them, one undo; a file that is not a track; a
    GeoJSON dropped on the map; the command in the Fichier menu; « Tout effacer »."""
    print("GPS track")
    node = shutil.which("node")
    if not node:
        print("  (no Node here: the GPS track is not tried)")
        return
    js = pathlib.Path(tmp) / "gps-track.mjs"
    js.write_text(GPS_TRACK_JS.replace("./helpers.mjs", (HERE / "helpers.mjs").as_uri()), encoding="utf-8")
    res = subprocess.run([node, str(js)], capture_output=True, text=True)
    if res.returncode:
        check(False, "GPS track: the recorded track is made (%s)" % res.stderr.strip()[:200])
        return
    t = json.loads(res.stdout)
    gpx = pathlib.Path(tmp) / "boucle-angkor.gpx"
    gpx.write_text('<?xml version="1.0"?>\n<gpx version="1.1" creator="e2e"><trk><name>Boucle d&apos;Angkor</name><trkseg>' +
                   "".join('<trkpt lat="%.7f" lon="%.7f"/>' % (a, b) for a, b in zip(t["lat"], t["lon"])) + "</trkseg></trk></gpx>", encoding="utf-8")
    bad = pathlib.Path(tmp) / "pas-un-trace.json"
    bad.write_text('{"type": "Feature", "geometry": {"type": "Point", "coordinates": [103.85, 13.41]}}', encoding="utf-8")

    page = new_page(context, errors, base, 1280, 800)
    forget_roads(page)
    page.click("#gps-box summary")
    page.set_input_files("#gps-file", str(bad))
    page.wait_for_function("document.getElementById('gps-status').textContent.includes('trajet')")
    status = page.inner_text("#gps-status")
    check("pas-un-trace.json" in status and "n'a pas de trajet" in status and page.evaluate("window.circuitEditor.state.waypoints.length") == 0,
          "GPS track: a file with no line in it is refused, and says why (« %s »)" % status)

    overpass = len(net.overpass_calls)
    page.set_input_files("#gps-file", str(gpx))
    page.wait_for_function("document.getElementById('gps-status').textContent.includes('calé sur les routes')", timeout=30000)
    st = page.evaluate("""(() => { const e = window.circuitEditor, rt = e.current.route;
      return { kind: e.state.kind, wps: e.state.waypoints.length, ok: !!(rt && rt.ok), len: rt ? rt.length : 0,
               name: document.getElementById('f-name').value, status: document.getElementById('gps-status').textContent,
               shown: !document.getElementById('gps-hide').hidden }; })()""")
    check(len(net.overpass_calls) > overpass, "GPS track: the roads around it are loaded")
    check(st["kind"] == "loop" and st["ok"] and 3 <= st["wps"] <= 15 and abs(st["len"] - t["length"]) < 0.03 * t["length"],
          "GPS track: the sample loop comes back as a loop on the roads, %d waypoints, %d m for %d m" % (st["wps"], st["len"], t["length"]))
    check("laissé" in st["status"] and "Annuler" in st["status"], "GPS track: the out and back is left out, and said (« %s »)" % st["status"])
    check(st["name"] == "Boucle d'Angkor" and st["shown"], "GPS track: the circuit takes the track's name; the track stays on the map")
    shot(page, shots, "gps-track.png")
    page.click("#undo")
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 0")
    check(True, "GPS track: one « Annuler » takes the course away")

    # Half of it, as GeoJSON, dropped on the map: a stage.
    half = len(t["lat"]) // 2
    geo = json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {},
                      "geometry": {"type": "LineString", "coordinates": [[b, a] for a, b in zip(t["lat"][:half], t["lon"][:half])]}}]})
    page.evaluate("""(text) => { const dt = new DataTransfer();
        dt.items.add(new File([text], 'moitie.geojson', { type: 'application/geo+json' }));
        const app = document.getElementById('app');
        app.dispatchEvent(new DragEvent('dragenter', { dataTransfer: dt, bubbles: true, cancelable: true }));
        app.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true })); }""", geo)
    page.wait_for_function("document.getElementById('gps-status').textContent.includes('Une spéciale')", timeout=30000)
    st = page.evaluate("({ kind: window.circuitEditor.state.kind, ok: !!(window.circuitEditor.current.route && window.circuitEditor.current.route.ok), photos: window.circuitEditor.state.photos.length })")
    check(st["kind"] == "stage" and st["ok"] and st["photos"] == 0, "GPS track: a .geojson dropped on the map is opened as a track (a stage), not taken for photos")

    page.click(".mb-btn[data-menu=file]")
    check("Ouvrir un tracé GPS…" in page.inner_text("body"), "GPS track: « Ouvrir un tracé GPS… » in the Fichier menu")
    page.keyboard.press("Escape")
    page.click("#tabbtn-trace")
    page.click("#clear")
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 0")
    check(page.evaluate("document.getElementById('gps-hide').hidden"), "GPS track: « Tout effacer » takes the track off the map too")
    page.close()


def libsearch_run(context, net, errors, base, shots):
    """The library: words, everyday words, family headings, favourites."""
    print("Object library: search, families, favourites")
    page = new_page(context, errors, base, 1280, 800)
    page.evaluate("localStorage.removeItem('circuit-editor.favorite-objects')")
    page.click("#tabbtn-objects")
    def kinds(q):
        page.fill("#obj-search", q)
        return page.evaluate("Array.from(document.querySelectorAll('#obj-lib .otile')).map(b => b.dataset.kind)")
    heads = page.evaluate("document.querySelectorAll('#obj-lib li.ohead').length")
    groups = page.evaluate("new Set(Array.from(document.querySelectorAll('#obj-lib .otile')).map(b => window.circuitEditor && b.dataset.kind)).size")
    check(heads >= 20, "all the library: one heading per family (%d headings, %d objects)" % (heads, groups))
    stilts = kinds("maison pilotis")
    names = page.evaluate("Array.from(document.querySelectorAll('#obj-lib .otile .oname')).map(n => n.textContent)")
    check(len(stilts) >= 3 and "house_ground_a" not in stilts and all("pilotis" in n.lower() for n in names),
          "two words: both must match (%s)" % names)
    temples = kinds("temple")
    check(any(k.startswith("wat_") for k in temples) and any("stupa" in k for k in temples), "« temple » finds the pagodas and the stupas (%d)" % len(temples))
    boats = kinds("boat")
    check(len(boats) >= 4 and "mekong_ferry" in boats, "an English word finds the French names through the identifiers (%d boats)" % len(boats))
    car = kinds("car")
    check("sedan_car_a" in car and not any(k in ("potter_kampong_chhnang", "blacksmith_forge") for k in car),
          "a short word widens only through a whole word (« car » finds the cars, not the craftspeople)")
    page.fill("#obj-search", "")
    page.locator("#obj-lib li", has=page.locator(".otile[data-kind='spirit_house']")).hover()
    page.click("#obj-lib .ostar[data-kind='spirit_house']")
    check(page.locator("#obj-fav-box").is_visible() and page.evaluate("document.querySelectorAll('#obj-fav .otile').length") == 1
          and page.evaluate("JSON.parse(localStorage.getItem('circuit-editor.favorite-objects'))") == ["spirit_house"],
          "a star puts the object in « Favoris », kept on this computer")
    page.click("#obj-fav .otile")
    check(page.locator("#obj-lib .otile[data-kind='spirit_house']").get_attribute("aria-pressed") == "true", "a favourite picks the object to place")
    page.keyboard.press("Escape")
    page.click("#obj-fav .ostar")
    check(page.locator("#obj-fav-box").is_hidden(), "its star again takes it out of the favourites")
    page.close()


def shop_state(page):
    return page.evaluate("(() => { const s = window.circuitEditor.shop; return { id: s.id, sel: s.sel, parts: s.recipe.parts, name: s.recipe.name, hit: s.recipe.hit || 'solid', yaw: s.cam.yaw, dist: s.cam.dist }; })()")


def view_pixel(page, fx, fy):
    """The colour the workshop's 3D view shows at a point (fractions of its width and height)."""
    page.wait_for_timeout(120)
    return page.evaluate("""([fx, fy]) => { const cv = document.getElementById('rc-view'), c = document.createElement('canvas');
        c.width = cv.width; c.height = cv.height; const x = c.getContext('2d'); x.drawImage(cv, 0, 0);
        return Array.from(x.getImageData(Math.floor(cv.width * fx), Math.floor(cv.height * fy), 1, 1).data); }""", [fx, fy])


def view_point(page, fx, fy):
    r = page.evaluate("(() => { const r = document.getElementById('rc-view').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()")
    return r[0] + r[2] * fx, r[1] + r[3] * fy


def recipes_run(context, net, errors, base, shots, tmp):
    """Objects made of data: the workshop, the library's family, the file, the shared library."""
    print("Objects made of data: the workshop")
    net.shared_recipes = None
    page = new_page(context, errors, base, 1280, 800)
    page.evaluate("['circuit-editor.recipes', 'circuit-editor.recipes-shared'].forEach((k) => localStorage.removeItem(k))")
    page.close()
    reads = net.recipes_reads
    page = new_page(context, errors, base, 1280, 800)
    page.wait_for_timeout(300)
    check(net.recipes_reads == reads + 1, "the shared library of recipes is asked of the site at opening, once")
    frame_and_load(page)
    for lat, lon in WAYPOINTS:
        click_latlon(page, lat, lon)
    page.wait_for_function("window.circuitEditor.current.result && window.circuitEditor.current.result.ok", timeout=30000)
    page.click("#tabbtn-settings")
    page.fill("#f-name", "Circuit au stupa")
    page.fill("#f-author", "e2e")
    page.click("#tabbtn-objects")
    groups = page.evaluate("Array.from(document.getElementById('obj-group').options).map(o => o.value)")
    check("recipes" not in groups and page.locator("#obj-make").is_visible(), "no recipe yet: no family of them, and « Fabriquer un objet… » in the Objets tab")

    # A new object: one box, seen in 3D.
    page.click("#obj-make")
    page.wait_for_selector("#rc-veil:not([hidden])")
    st = shop_state(page)
    check(len(st["parts"]) == 1 and st["parts"][0]["t"] == "box" and st["sel"] == 0 and "1 pièce" in page.inner_text("#rc-figures"),
          "the workshop opens on one box (%s)" % page.inner_text("#rc-figures").replace(" ", " "))
    centre, corner = view_pixel(page, 0.5, 0.5), view_pixel(page, 0.02, 0.02)
    check(page.locator("#rc-nogl").is_hidden() and corner[:3] == [237, 242, 245] and centre[:3] != corner[:3],
          "the 3D view draws it (the middle %s, the background %s)" % (centre[:3], corner[:3]))
    check(page.locator("#rc-save").is_enabled() and page.locator("#rc-delete").is_hidden() and page.locator("#rc-share-box").is_hidden(),
          "a new object: nothing to delete or share yet")
    # Parts are added on the chosen one, in its colour.
    page.click("#rc-add button[data-shape=cyl]")
    st = shop_state(page)
    check(len(st["parts"]) == 2 and st["sel"] == 1 and st["parts"][1]["t"] == "cyl" and st["parts"][1]["at"] == [0, 1, 0] and st["parts"][1]["color"] == st["parts"][0]["color"],
          "« + Cylindre » stands a cylinder on the chosen part, in its colour (%s)" % st["parts"][1])
    page.fill("#rc-w", "1.5")
    page.fill("#rc-d", "1.5")
    page.fill("#rc-h", "2")
    page.dispatch_event("#rc-h", "change")
    page.fill("#rc-top", "0.6")
    page.dispatch_event("#rc-top", "change")
    page.fill("#rc-sides", "16")
    page.dispatch_event("#rc-sides", "change")
    page.fill("#rc-color", "#f2efe6")
    page.dispatch_event("#rc-color", "change")
    page.select_option("#rc-finish", "paint")
    st = shop_state(page)
    check(st["parts"][1] == {"t": "cyl", "at": [0, 1, 0], "size": [1.5, 2, 1.5], "color": "#f2efe6", "m": "paint", "top": 0.6, "sides": 16},
          "its size, its top, its faces, its colour and its finish are set by the form (%s)" % st["parts"][1])
    page.fill("#rc-w", "0")
    check(shop_state(page)["parts"][1]["size"][0] == 1.5, "a size under 2 cm is not taken")
    page.dispatch_event("#rc-w", "change")
    check(page.input_value("#rc-w") == "1.5", "and the field comes back to the part's size")
    for shape in ("sphere", "cone", "roof"):
        page.click("#rc-add button[data-shape=%s]" % shape)
    st = shop_state(page)
    fig = page.inner_text("#rc-figures").replace(" ", " ").replace(" ", " ")
    check([p["t"] for p in st["parts"]] == ["box", "cyl", "sphere", "cyl", "roof"] and st["parts"][3].get("top") == 0 and st["parts"][2]["at"] == [0, 3, 0]
          and "5 pièces" in fig and "coût 324" in fig, "a sphere, a cone (a cylinder with no top) and a roof, each on the one before (%s)" % fig)
    check(page.locator("#rc-cyl").is_hidden() and page.locator("#rc-sides-box").is_hidden(), "a roof has neither top section nor faces to set")
    # Undo and redo, in the workshop only.
    page.keyboard.press("Control+z")
    check(len(shop_state(page)["parts"]) == 4 and page.evaluate("window.circuitEditor.state.waypoints.length") == 4, "Ctrl+Z takes back the last part (and nothing of the circuit)")
    page.keyboard.press("Control+y")
    check(len(shop_state(page)["parts"]) == 5, "Ctrl+Y gives it back")
    # The keys move the chosen part as the view shows it.
    at = shop_state(page)["parts"][4]["at"]
    page.keyboard.press("ArrowRight")
    page.keyboard.press("PageUp")
    page.keyboard.press("Shift+ArrowUp")
    at2 = shop_state(page)["parts"][4]["at"]
    check([round(at2[i] - at[i], 2) for i in range(3)] == [0.1, 0.1, -0.5], "the arrows move the chosen part, Page ↑ raises it, Maj makes larger steps (%s)" % at2)
    page.keyboard.press("Control+z")
    check(shop_state(page)["parts"][4]["at"] == at, "one Ctrl+Z for a run of moves")
    # The view: a click chooses a part, a click beside chooses none, a drag turns the view, the wheel comes nearer.
    x, y = view_point(page, 0.03, 0.05)
    page.mouse.click(x, y)
    check(shop_state(page)["sel"] == -1 and page.locator("#rc-part").is_hidden(), "a click beside the object chooses no part")
    x, y = view_point(page, 0.5, 0.5)
    page.mouse.click(x, y)
    picked = shop_state(page)["sel"]
    check(picked >= 0 and page.locator("#rc-part").is_visible(), "a click on the object chooses the part under it (part %d)" % (picked + 1))
    yaw, dist = shop_state(page)["yaw"], shop_state(page)["dist"]
    x, y = view_point(page, 0.06, 0.5)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 60, y, steps=4)
    page.mouse.up()
    page.mouse.wheel(0, -300)
    st = shop_state(page)
    check(abs(st["yaw"] - yaw) > 0.3 and st["dist"] < dist * 0.8 and st["sel"] == picked, "a drag turns the view and the wheel comes nearer (the part stays chosen)")
    page.click("#rc-fit")
    st2 = shop_state(page)
    check(abs(st2["dist"] - dist) < 1e-6 and st2["yaw"] == st["yaw"], "« Voir tout » frames the object again, from the side it is seen from")
    # A drag on the chosen part moves it at its height.
    x, y = view_point(page, 0.5, 0.5)
    page.mouse.click(x, y)
    picked = shop_state(page)["sel"]
    before = shop_state(page)["parts"][picked]["at"]
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 30, y + 6, steps=5)
    page.mouse.up()
    after = shop_state(page)["parts"][picked]["at"]
    check(after[1] == before[1] and (after[0] != before[0] or after[2] != before[2]), "dragging the chosen part slides it at its height (%s -> %s)" % (before, after))
    page.keyboard.press("Control+z")
    check(shop_state(page)["parts"][picked]["at"] == before, "and Ctrl+Z puts it back")
    # Twin, copy, delete.
    page.evaluate("document.querySelectorAll('#rc-parts button')[4].click()")
    page.fill("#rc-x", "1.2")
    page.fill("#rc-ry", "30")
    page.dispatch_event("#rc-ry", "change")
    page.click("#rc-part-mirror")
    st = shop_state(page)
    check(len(st["parts"]) == 6 and st["parts"][5]["at"][0] == -1.2 and st["parts"][5]["rot"] == [0, -30, 0], "« En miroir » adds the twin on the other side (%s)" % st["parts"][5])
    page.click("#rc-part-dup")
    check(len(shop_state(page)["parts"]) == 7, "« Dupliquer » adds a copy beside")
    page.keyboard.press("Delete")
    page.click("#rc-part-del")
    check(len(shop_state(page)["parts"]) == 5, "Suppr and « Supprimer la pièce » take a part away each")
    page.select_option("#rc-hit", "soft")
    check(shop_state(page)["hit"] == "soft", "the collisions of the object: a soft obstacle")
    page.select_option("#rc-hit", "solid")
    # Saving needs a name.
    page.click("#rc-save")
    check(page.evaluate("localStorage.getItem('circuit-editor.recipes')") is None and page.evaluate("document.activeElement.id") == "rc-name", "no name: not saved, the name is asked for")
    page.fill("#rc-name", "Stupa d'essai")
    shot(page, shots, "desktop-workshop.png")
    page.click("#rc-save")
    kept = json.loads(page.evaluate("localStorage.getItem('circuit-editor.recipes')"))
    check(list(kept) == ["stupa_d_essai"] and kept["stupa_d_essai"]["name"] == "Stupa d'essai" and len(kept["stupa_d_essai"]["parts"]) == 5 and kept["stupa_d_essai"]["by"] == "e2e"
          and re.match(r"^\d{4}-\d\d-\d\dT", kept["stupa_d_essai"]["updated"]) is not None, "saved on this computer under an identifier made from its name (%s)" % list(kept))
    check(page.locator("#rc-delete").is_visible() and "Sur cet ordinateur seulement" in page.inner_text("#rc-share-status"), "once saved it can be deleted or shared")
    # Closing with a change asks first.
    page.fill("#rc-name", "Stupa d'essai bis")
    page.click("#rc-close")
    check(page.locator("#rc-ask").is_visible() and page.locator("#rc-veil").is_visible(), "closing with a change not saved asks first")
    page.click("#rc-ask-no")
    check(page.locator("#rc-ask").is_hidden() and page.locator("#rc-veil").is_visible(), "« Non, continuer » stays in the workshop")
    page.keyboard.press("Escape")
    page.click("#rc-ask-yes")
    check(page.locator("#rc-veil").is_hidden(), "« Oui, fermer » closes it")
    # The library has it, in a family of its own, with its picture.
    groups = page.evaluate("Array.from(document.getElementById('obj-group').options).map(o => [o.value, o.textContent])")
    check(groups[1][0] == "recipes" and "Faits de données (1)" in groups[1][1].replace(" ", " "), "the library has a family « Faits de données » (%s)" % groups[1][1])
    tile = page.locator("#obj-lib .otile[data-kind=stupa_d_essai]")
    check(tile.count() == 1 and page.evaluate("document.querySelector('#obj-lib .otile').dataset.kind") == "stupa_d_essai" and "Stupa d'essai" in tile.inner_text()
          and "blob:" in page.evaluate("document.querySelector('#obj-lib .otile[data-kind=stupa_d_essai] .othumb').getAttribute('style')"),
          "its tile comes first, with a picture drawn here")
    page.fill("#obj-search", "stupa essai")
    check("stupa_d_essai" in page.evaluate("Array.from(document.querySelectorAll('#obj-lib .otile')).map(b => b.dataset.kind)"), "the search finds it by its name")
    page.fill("#obj-search", "")

    # Placed like any object; the file carries its recipe.
    tile.click()
    spot = page.evaluate("(() => { const l = window.circuitEditor.current.route.line, k = Math.floor(l.lat.length / 3); return [l.lat[k] + 0.0004, l.lon[k]]; })()")
    click_latlon(page, spot[0], spot[1])
    page.wait_for_function("window.circuitEditor.state.objects.length === 1")
    page.keyboard.press("Escape")
    sel = page.inner_text("#obj-sel").replace(" ", " ")
    check(page.evaluate("window.circuitEditor.state.objects[0].kind") == "stupa_d_essai" and "Stupa d'essai" in sel and "fait de données" in sel
          and page.locator("#obj-recipe").is_visible() and page.locator("#obj-improve").is_hidden() and page.locator(".omark").count() == 1,
          "placed on the map like the game's own objects; its panel offers the workshop (%s)" % sel.split("\n")[0])
    page.evaluate("document.getElementById('obj-retouch').open = true")
    check(page.locator("#obj-colors input[type=color]").count() >= 1, "« Retoucher » offers its main colours (%d)" % page.locator("#obj-colors input[type=color]").count())
    page.evaluate("document.getElementById('obj-retouch').open = false")
    track = page.evaluate("window.circuitEditor.prepareExport().then(o => o.track)")
    made = track["objects"]["made"]
    check(track["objects"]["items"][0][0] == "stupa_d_essai" and track["recipes"]["v"] == 1 and list(track["recipes"]["kinds"]) == ["stupa_d_essai"]
          and track["recipes"]["kinds"]["stupa_d_essai"]["parts"] == kept["stupa_d_essai"]["parts"], "the file carries the recipe of the object placed")
    hash0 = track["hash"]
    # Changed in the workshop from the object placed: the file follows, the course's hash does not move.
    page.wait_for_timeout(1100)
    page.click("#obj-recipe")
    page.wait_for_selector("#rc-veil:not([hidden])")
    check(page.input_value("#rc-name") == "Stupa d'essai" and len(shop_state(page)["parts"]) == 5, "« Modifier dans l'atelier… » opens it on that object")
    page.evaluate("document.querySelectorAll('#rc-parts button')[0].click()")
    page.fill("#rc-color", "#a03c28")
    page.dispatch_event("#rc-color", "change")
    page.click("#rc-save")
    page.click("#rc-close")
    track = page.evaluate("window.circuitEditor.prepareExport().then(o => o.track)")
    check(track["recipes"]["kinds"]["stupa_d_essai"]["parts"][0]["color"] == "#a03c28" and track["objects"]["made"] != made and track["hash"] == hash0,
          "a recipe changed: the file has the new one, its objects are dated again, the hash of the course stays")
    page.click("#tabbtn-send")
    with page.expect_download() as info:
        page.click("#download")
    target = pathlib.Path(tmp) / info.value.suggested_filename
    info.value.save_as(str(target))
    node = shutil.which("node")
    if node:
        res = subprocess.run([node, str(HERE / "validate.mjs"), str(target)], capture_output=True, text=True)
        check(res.returncode == 0, "the downloaded file with a recipe fits the schema and the rules: %s" % (res.stdout.strip() or res.stderr.strip())[-90:])

    # Sharing: the site's file, written with the token of the Envoi tab.
    page.click("#tabbtn-objects")
    page.hover("#obj-lib .otile[data-kind=stupa_d_essai]")
    page.click("#obj-lib .oimp[data-recipe=stupa_d_essai]")
    page.wait_for_selector("#rc-veil:not([hidden])")
    page.evaluate("document.getElementById('f-token').value = ''")
    page.click("#rc-share")
    check("jeton" in page.inner_text("#rc-share-status") and "tracks/objects.json" not in net.github_files, "sharing needs the GitHub token")
    page.evaluate("(t) => { document.getElementById('f-token').value = t; }", FAKE_TOKEN)
    page.click("#rc-share")
    page.wait_for_function("document.getElementById('rc-share-status').textContent.includes('partagée du site')")
    lib = json.loads(net.github_files["tracks/objects.json"][1])
    check(lib["v"] == 1 and list(lib["kinds"]) == ["stupa_d_essai"] and lib["kinds"]["stupa_d_essai"]["parts"][0]["color"] == "#a03c28"
          and page.locator("#rc-share").is_disabled() and page.locator("#rc-unshare").is_visible(),
          "« Partager sur le site » writes tracks/objects.json (%d recipe)" % len(lib["kinds"]))
    page.click("#rc-close")
    page.close()

    # Another computer: nothing kept, the shared library gives the object (and one more).
    sample = json.loads((HERE / "fixtures" / "recipes-sample.json").read_text(encoding="utf-8"))
    lib["kinds"]["portique"] = dict(sample["kinds"]["portique"], updated="2026-12-03T10:00:00Z")
    net.shared_recipes = json.dumps(lib).encode()
    page = new_page(context, errors, base, 1280, 800)
    page.evaluate("['circuit-editor.recipes', 'circuit-editor.recipes-shared'].forEach((k) => localStorage.removeItem(k))")
    page.close()
    page = new_page(context, errors, base, 1280, 800, keep_offer=True)
    if page.locator("#draft").is_visible():
        page.click("#draft-ignore")
    page.click("#tabbtn-objects")
    page.wait_for_function("document.querySelectorAll('#obj-lib .otile[data-kind=portique]').length === 1")
    first = page.evaluate("Array.from(document.querySelectorAll('#obj-lib .otile')).slice(0, 2).map(b => b.dataset.kind)")
    check(first == ["portique", "stupa_d_essai"] and page.evaluate("localStorage.getItem('circuit-editor.recipes')") is None,
          "elsewhere, the shared library gives its objects (%s), none kept there" % ", ".join(first))
    # The site out of reach: the library as last read. The file gone from the site: no shared object.
    def again():
        page.reload()
        page.wait_for_function("window.circuitEditor && window.circuitEditor.map")
        if page.locator("#draft").is_visible():
            page.click("#draft-ignore")
        page.click("#tabbtn-objects")
        page.wait_for_timeout(300)
    net.recipes_down = True
    seen = len(errors)
    again()
    check(page.locator("#obj-lib .otile[data-kind=portique]").count() == 1, "the site out of reach: the shared library as last read")
    # The browser's console names the request that failed: the one error expected here.
    errors[seen:] = [e for e in errors[seen:] if "ERR_FAILED" not in e and "Failed to load resource" not in e]
    net.recipes_down = False
    net.shared_recipes = None
    again()
    check(page.locator("#obj-lib .otile[data-kind=portique]").count() == 0 and page.evaluate("localStorage.getItem('circuit-editor.recipes-shared')") is None,
          "a shared library that is gone takes its objects away")
    # A file brings its own recipes: opened where none is known, its object has its model.
    page.reload()
    page.wait_for_function("window.circuitEditor && window.circuitEditor.map")
    if page.locator("#draft").is_visible():
        page.click("#draft-ignore")
    page.set_input_files("#open-file", str(target))
    page.wait_for_function("window.circuitEditor.state.objects.length === 1", timeout=30000)
    page.click("#tabbtn-objects")
    back = json.loads(page.evaluate("localStorage.getItem('circuit-editor.recipes')") or "{}")
    check(list(back) == ["stupa_d_essai"] and back["stupa_d_essai"]["parts"][0]["color"] == "#a03c28" and page.locator("#obj-lib .otile[data-kind=stupa_d_essai]").count() == 1
          and "blob:" in page.evaluate("document.querySelector('.omark .othumb').getAttribute('style')"),
          "a file opened brings its recipes: kept here, its object drawn with its picture")
    # Deleting: asked first; the object placed stays in the file, without a model.
    page.hover("#obj-lib .otile[data-kind=stupa_d_essai]")
    page.click("#obj-lib .oimp[data-recipe=stupa_d_essai]")
    page.wait_for_selector("#rc-veil:not([hidden])")
    page.click("#rc-delete")
    check(page.locator("#rc-ask").is_visible() and "Supprimer" in page.inner_text("#rc-ask-text"), "deleting an object asks first")
    page.click("#rc-ask-yes")
    check(page.locator("#rc-veil").is_hidden() and page.evaluate("localStorage.getItem('circuit-editor.recipes')") is None
          and page.locator("#obj-lib .otile[data-kind=stupa_d_essai]").count() == 0 and page.evaluate("window.circuitEditor.state.objects.length") == 1,
          "deleted from this computer and from the library; the object placed stays")
    # A recipe pasted as text.
    page.keyboard.press("Control+k")
    page.fill("#palette-input", "fabriquer")
    page.keyboard.press("Enter")
    page.wait_for_selector("#rc-veil:not([hidden])")
    check(len(shop_state(page)["parts"]) == 1, "the command « Fabriquer un objet… » opens the workshop on a new object")
    page.evaluate("document.getElementById('rc-json-box').open = true")
    page.fill("#rc-json", json.dumps(dict(sample["kinds"]["essai_formes"], parts=sample["kinds"]["essai_formes"]["parts"] + [{"t": "torus"}])))
    page.click("#rc-json-apply")
    st = shop_state(page)
    check(len(st["parts"]) == 10 and st["name"] == "Essai des formes" and st["hit"] == "soft" and "coût 624" in page.inner_text("#rc-figures").replace(" ", " "),
          "a recipe pasted as text is read, its bad part left out (%d parts)" % len(st["parts"]))
    shot(page, shots, "desktop-workshop-shapes.png")
    page.fill("#rc-json", "{ not json")
    page.click("#rc-json-apply")
    check(len(shop_state(page)["parts"]) == 10, "a text that is not a recipe changes nothing")
    page.click("#rc-close")
    page.click("#rc-ask-yes")
    page.evaluate("['circuit-editor.recipes', 'circuit-editor.recipes-shared'].forEach((k) => localStorage.removeItem(k))")
    net.github_files.pop("tracks/objects.json", None)
    # The circuit this run downloaded is not left in « Mes circuits ».
    page.on("dialog", lambda d: d.accept())
    page.click("#tabbtn-send")
    mine = page.locator("#circuits li", has_text="Circuit au stupa").locator(".circuit-del")
    while mine.count():
        n = mine.count()
        mine.first.click()
        page.wait_for_timeout(300)
        if mine.count() == n:
            break
    page.click("#clear")
    page.close()


def factory_packet(kind, name, revision=1, landmark=None, position=None, parts=None):
    """A packet as Chantrea 3D Factory writes it (its exporters/circuit_editor.py): the same keys, the same text."""
    parts = parts or [{"t": "box", "at": [0.0, 0.5, 0.0], "size": [1.8, 1.0, 0.6], "color": "#c92a2a"},
                      {"t": "cyl", "at": [0.6, 0.0, 0.0], "size": [0.6, 0.1, 0.6], "color": "#212529", "top": 1.0, "sides": 12}]
    pkg = {"v": 1, "type": "chantrea-object", "kind": kind, "name": name, "made": "2026-12-05T08:00:00+07:00", "by": "chantrea-3d-factory",
           "credit": "Chantrea Systems", "recipe": {"name": name, "hit": "body", "parts": parts, "by": "Chantrea Systems"},
           "landmark": landmark, "position": position,
           "model": {"factory_ref": "lot-%s" % kind, "method": "photogrammetry", "measured": True, "scale": 1.0, "size_m": [1.8, 1.0, 0.6],
                     "parts": len(parts), "cost": 40, "f_score": 0.9, "game_check": {"ok": True, "parts": len(parts), "parts_kept": len(parts), "game_revision": "3088fa3"}},
           "picture": kind + ".png", "preview": kind + "-apercu.png", "status": "new", "taken": None, "revision": revision}
    return json.dumps(pkg, indent=1, ensure_ascii=False)


DEPOT_JS = """async (files) => {
    const root = await navigator.storage.getDirectory();
    try { await root.removeEntry('depot', { recursive: true }); } catch (e) {}
    const box = await root.getDirectoryHandle('depot', { create: true });
    const put = async (d, name, data) => { const w = await (await d.getFileHandle(name, { create: true })).createWritable(); await w.write(data); await w.close(); };
    for (const [name, text, b64] of files) await put(name.startsWith('.git/') ? await box.getDirectoryHandle('.git', { create: true }) : box, name.replace('.git/', ''),
        b64 ? Uint8Array.from(atob(b64), c => c.charCodeAt(0)) : text);
    return window.circuitEditor.useDepot(box); }"""
DEPOT_READ_JS = """async (name) => { const box = await (await navigator.storage.getDirectory()).getDirectoryHandle('depot');
    return (await (await box.getFileHandle(name)).getFile()).text(); }"""


def depot_rows(page, where="#depot-list"):
    return page.evaluate("""(sel) => Array.from(document.querySelectorAll(sel + ' > li')).map(li => ({ kind: li.dataset.kind || '',
        text: li.textContent.replace(/\\u00a0|\\u202f/g, ' '), img: !!li.querySelector('img'), acts: Array.from(li.querySelectorAll('button')).map(b => b.dataset.act) }))""", where)


def factory_run(context, net, errors, base, shots):
    """Objects arriving from Chantrea 3D Factory (the drop box), and a monument's place found again in OpenStreetMap."""
    print("Objects from Chantrea 3D Factory: the drop box, and OpenStreetMap for a monument's place")
    case = json.loads((HERE / "fixtures" / "geo" / "rond_point_dans_l_incertitude.json").read_text(encoding="utf-8"))
    far = json.loads((HERE / "fixtures" / "geo" / "monument_hors_incertitude.json").read_text(encoding="utf-8"))
    page = new_page(context, errors, base, 1280, 800)
    page.evaluate("['circuit-editor.recipes', 'circuit-editor.landmarks', 'circuit-editor.monument-osm', 'circuit-editor.monuments'].forEach((k) => localStorage.removeItem(k))")
    page.close()
    page = new_page(context, errors, base, 1280, 800)
    page.evaluate("""() => { window.__toasts = []; new MutationObserver(() => window.__toasts.push(document.getElementById('toast').textContent))
      .observe(document.getElementById('toast'), { childList: true, subtree: true, characterData: true }); }""")
    # The command, from the Fichier menu and from Ctrl+K: the Objets tab, and Chrome's folder picker (here a stand-in, left unanswered).
    page.evaluate("() => { window.__picked = []; window.showDirectoryPicker = async (o) => { window.__picked.push(o.id); throw new DOMException('fermé', 'AbortError'); }; }")
    page.click("#tabbtn-trace")
    page.click(".mb-btn[data-menu=file]")
    page.locator(".mb-pop .mi", has_text="Ouvrir la boîte de dépôt").click()
    page.wait_for_function("window.__picked.length === 1")
    check(page.locator("#tab-objects").is_visible() and page.evaluate("window.__picked") == ["depot"] and page.evaluate("window.circuitEditor.depot.state") == "none",
          "Fichier, « Ouvrir la boîte de dépôt… »: the Objets tab and the folder picker; no folder chosen, nothing opened")
    page.click("#tabbtn-trace")
    page.keyboard.press("Control+k")
    page.fill("#palette-input", "factory")
    page.keyboard.press("Enter")
    page.wait_for_function("window.__picked.length === 2")
    check(page.locator("#tab-objects").is_visible(), "Ctrl+K, « factory », Entrée: the same")
    check(page.locator("#depot-open").is_visible() and page.locator("#depot-read").is_hidden() and "boîte de dépôt" in page.inner_text("#depot-status"),
          "no drop box opened yet: the Objets tab says what it is and offers to open it")

    # The box as the Factory leaves it: a git repository, a packet being written, a file that is not a packet.
    png = base64.b64encode(PNG_1X1).decode("ascii")
    scooter = factory_packet("scooter", "Honda Wave 110")
    gps = case["expected"]["gps"]
    rond = factory_packet("rond_point_e2e", "Monument du rond-point", landmark={"id": "rond-point-e2e", "kind": "rond_point_e2e", "lat": gps["lat"], "lon": gps["lon"],
                          "heading": None, "size": 1.0, "photo": "", "osm": None, "added": "2026-12-05"},
                          position={"source_kind": "gps", "source": "exif", "uncertainty_m": gps["uncertainty_m"], "attribution": None})
    lat0, lon0 = WAYPOINTS[0]
    # Beside the road: 30 m from the course, clear of its carriageway (the road runs north from the first waypoint).
    stele = factory_packet("stele_e2e", "Stèle du bord de route", landmark={"id": "stele-e2e", "kind": "stele_e2e", "lat": lat0 + 0.0003, "lon": lon0 + 0.0003, "heading": 90.0,
                           "size": 1.0, "photo": "", "osm": "node/77", "added": "2026-12-05"},
                           position={"source_kind": "osm", "source": "node/77", "uncertainty_m": 2.0, "attribution": "© les contributeurs d'OpenStreetMap"})
    files = [["scooter.json", scooter, ""], ["scooter.png", "", png], ["scooter-apercu.png", "", png],
             ["rond_point_e2e.json", rond, ""], ["rond_point_e2e.png", "", png], ["stele_e2e.json", stele, ""],
             ["vieux.json", factory_packet("vieux", "Vieux modèle"), ""],
             ["pas_un_paquet.json", '{"hello": 1}', ""], ["autre.json", factory_packet("quelqu_un_d_autre", "Mal nommé"), ""],
             ["scooter.json.part", "{", ""], ["README.md", "# boîte", ""], [".gitignore", "*.part\n", ""], [".git/config", "[core]", ""], [".git/abc.json", "{}", ""]]
    opened = page.evaluate(DEPOT_JS, files)
    rows = depot_rows(page)
    check(opened and [r["kind"] for r in rows] == ["rond_point_e2e", "scooter", "stele_e2e", "vieux"] and "nouveaux : 4" in page.inner_text("#depot-status").replace(" ", " "),
          "the box opened: the four new packets listed (%s)" % page.inner_text("#depot-status").replace(" ", " "))
    sc = next(r for r in rows if r["kind"] == "scooter")
    check(sc["img"] and "Honda Wave 110" in sc["text"] and "2 pièces" in sc["text"] and "Chantrea Systems" in sc["text"] and "Sans place" in sc["text"]
          and sc["acts"] == ["take", "refuse"], "a packet shows its picture, name, parts, credit, and that it has no place: %s" % sc["text"][:150])
    rp = next(r for r in rows if r["kind"] == "rond_point_e2e")
    check("GPS des photos, à 9,0 m près" in rp["text"] and "recalée sur OpenStreetMap" in rp["text"], "a monument's packet says where its place comes from and how sure it is")
    bad = depot_rows(page, "#depot-done")
    check(len(bad) == 2 and any("pas un paquet" in b["text"] for b in bad) and any("nom de sa sorte" in b["text"] for b in bad),
          "a file that is no packet, or not named after its kind, is set aside with the reason; .git, .part and README are never read (%d set aside)" % len(bad))
    shot(page, shots, "depot-arrived.png")
    read = page.evaluate("window.circuitEditor.depot.read")
    page.wait_for_timeout(5)
    page.keyboard.press("Control+k")
    page.fill("#palette-input", "boîte de dépôt")
    page.keyboard.press("Enter")
    page.wait_for_function("window.circuitEditor.depot.read > %d" % read)
    check(page.evaluate("window.__picked.length") == 2 and page.evaluate("window.circuitEditor.depot.state") == "open",
          "the command on an open box reads it again, without asking for a folder")

    # Taken: the recipe in this computer's library, the packet says so, the Factory's text otherwise untouched.
    page.locator("#depot-list li[data-kind=scooter] button[data-act=take]").click()
    page.wait_for_function("window.circuitEditor.recipes.local.scooter && window.circuitEditor.depot.list.find(e => e.file === 'scooter.json').packet.status === 'taken'")
    after = page.evaluate(DEPOT_READ_JS, "scooter.json")
    a, b = scooter.split("\n"), after.split("\n")
    d_after = json.loads(after)
    same = dict(d_after, status="new", taken=None) == json.loads(scooter)
    kept_lines = [x for x in a if x not in b]
    check(d_after["status"] == "taken" and d_after["taken"]["date"].startswith("20") and "bibliothèque" in d_after["taken"]["note"] and same
          and kept_lines == [' "status": "new",', ' "taken": null,'] and len(b) == len(a) + 3 and not after.endswith("\n"),
          "« Prendre »: the packet comes back « taken » with the date; only those two entries of the Factory's text change (%s)" % d_after["taken"]["note"])
    lib = page.evaluate("[window.circuitEditor.recipes.local.scooter.name, window.circuitEditor.recipes.local.scooter.parts.length, window.circuitEditor.recipes.local.scooter.by]")
    done = depot_rows(page, "#depot-done")
    check(lib == ["Honda Wave 110", 2, "Chantrea Systems"] and any(r["kind"] == "scooter" and "Pris le" in r["text"] and "place" in r["acts"] for r in done)
          and [r["kind"] for r in depot_rows(page)] == ["rond_point_e2e", "stele_e2e", "vieux"],
          "its recipe is in the library with the Factory's credit; the packet moves to « Déjà pris ou refusés », with « Poser »: %s" % lib)
    page.select_option("#obj-group", "recipes")
    check(page.locator("#obj-lib .otile[data-kind=scooter]").count() == 1, "the object is in the family « Faits de données », ready to be placed")
    page.select_option("#obj-group", "")

    # A recipe already here under that name: asked before it is replaced.
    page.evaluate("() => { const r = window.circuitEditor.recipes; r.local.vieux = { name: 'Le mien', hit: 'none', parts: [{ t: 'box', at: [0, 0.5, 0], size: [1, 1, 1], color: '#ffffff' }], by: 'moi', updated: '2026-12-01T00:00:00Z' }; }")
    page.locator("#depot-list li[data-kind=vieux] button[data-act=take]").click()
    page.wait_for_selector("#depot-list li[data-kind=vieux] button[data-act=take-yes]")
    check("déjà sur cet ordinateur" in page.inner_text("#depot-list li[data-kind=vieux]") and page.evaluate("window.circuitEditor.recipes.local.vieux.name") == "Le mien",
          "a recipe of that name is already on this computer: the editor asks before replacing it")
    page.locator("#depot-list li[data-kind=vieux] button[data-act=no]").click()
    check(page.evaluate("window.circuitEditor.recipes.local.vieux.name") == "Le mien" and json.loads(page.evaluate(DEPOT_READ_JS, "vieux.json"))["status"] == "new",
          "« Non »: nothing changes, the packet stays new")
    # Refused, with the reason the Factory will read.
    page.locator("#depot-list li[data-kind=vieux] button[data-act=refuse]").click()
    page.fill("#depot-list li[data-kind=vieux] input.why", "Trop grossier : les roues manquent.")
    page.locator("#depot-list li[data-kind=vieux] button[data-act=refuse-yes]").click()
    page.wait_for_function("window.circuitEditor.depot.list.find(e => e.file === 'vieux.json').packet.status === 'refused'")
    refused = json.loads(page.evaluate(DEPOT_READ_JS, "vieux.json"))
    check(refused["status"] == "refused" and refused["taken"]["note"] == "Trop grossier : les roues manquent." and page.evaluate("window.circuitEditor.recipes.local.vieux.name") == "Le mien",
          "« Refuser… »: the packet comes back « refused » with the reason; the library is untouched")

    # A monument whose place is a phone's GPS: taken, then OpenStreetMap is asked with the Factory's own question,
    # and the roundabout within the uncertainty takes it.
    net.snap_body = json.dumps(case["input"]["overpass_response"]).encode("utf-8")
    net.snap_calls = []
    page.locator("#depot-list li[data-kind=rond_point_e2e] button[data-act=take]").click()
    page.wait_for_function("window.circuitEditor.depot.list.find(e => e.file === 'rond_point_e2e.json').packet.status === 'taken'", timeout=30000)
    mark = page.evaluate("window.circuitEditor.landmarks().find(m => m.id === 'rond-point-e2e')")
    auto = next(c for c in case["expected"]["candidates"] if c["element"] == case["expected"]["auto"])
    check(net.snap_calls and net.snap_calls[0] == case["expected"]["query"]["text"], "OpenStreetMap is asked the Factory's question, word for word (%d m round the GPS)" % case["expected"]["query"]["radius_in_query"])
    check(mark and mark["osm"] == auto["element"] and abs(mark["lat"] - auto["lat"]) < 1e-7 and abs(mark["lon"] - auto["lon"]) < 1e-7 and mark["source_kind"] == "osm"
          and mark["gps"] == {"lat": gps["lat"], "lon": gps["lon"], "uncertainty_m": gps["uncertainty_m"]},
          "the nearest element is within the uncertainty: the monument is moved onto it, as in the Factory (%s, %.1f m)" % (auto["element"], auto["distance_m"]))
    note = json.loads(page.evaluate(DEPOT_READ_JS, "rond_point_e2e.json"))["taken"]["note"]
    name = page.evaluate("window.circuitEditor.recipes.local.rond_point_e2e.name")
    check(auto["element"] in note and (not auto["name"] or name == auto["name"]), "the packet says where the monument was snapped (%s); its name in OpenStreetMap becomes the object's (« %s »)" % (note[-60:], name))
    page.click("#tabbtn-photos")
    row = page.locator("#monuments li[data-id=rond-point-e2e]")
    text = row.inner_text().replace(" ", " ")
    check(row.count() == 1 and "modélisé par la Factory" in text and "OpenStreetMap, " + auto["element"] in text and "loin du tracé" in text,
          "the monument is among the known ones, listed with its place's source even far from any course")
    row.locator("button[data-act=line]").click()
    line = row.locator("textarea").input_value()
    check("id: 'rond-point-e2e'" in line and "kind: 'rond_point_e2e'" in line and "osm: '%s'" % auto["element"] in line and "heading: null" in line,
          "« Ligne pour landmarks.js »: the line to add to the site, heading left open: %s" % " ".join(line.split()))
    shot(page, shots, "monument-snapped.png")
    # Back to the GPS, then a search that finds nothing near enough: the place is kept, the candidates are shown.
    row.locator("button[data-act=snap]").click()
    page.wait_for_selector("#monuments li[data-id=rond-point-e2e] button[data-act=back]")
    cands = page.evaluate("Array.from(document.querySelectorAll('#monuments li[data-id=rond-point-e2e] .snap-list li')).map(li => li.textContent.replace(/\\u00a0/g, ' '))")
    check(len(cands) == len(case["expected"]["candidates"]) and "retenu" in cands[0], "asked again: the candidates in the Factory's order, the one kept marked (%s)" % " | ".join(cands))
    page.locator("#monuments li[data-id=rond-point-e2e] button[data-act=back]").click()
    page.wait_for_function("(() => { const m = window.circuitEditor.landmarks().find(q => q.id === 'rond-point-e2e'); return m && !m.osm; })()")
    mark = page.evaluate("window.circuitEditor.landmarks().find(m => m.id === 'rond-point-e2e')")
    check(mark["lat"] == gps["lat"] and mark["lon"] == gps["lon"] and mark["source_kind"] == "gps" and page.evaluate("window.circuitEditor.recipes.local.rond_point_e2e.name") == "Monument du rond-point",
          "« Revenir à la place d'avant »: the GPS place and the Factory's name are back")
    net.snap_body = json.dumps(far["input"]["overpass_response"]).encode("utf-8")
    page.evaluate("() => { const l = JSON.parse(localStorage.getItem('circuit-editor.landmarks')); l[0].gps.uncertainty_m = 5; l[0].uncertainty_m = 5; localStorage.setItem('circuit-editor.landmarks', JSON.stringify(l)); }")
    page.reload()
    page.wait_for_function("window.circuitEditor && window.circuitEditor.map")
    if page.locator("#draft").is_visible():
        page.click("#draft-ignore")
    page.click("#tabbtn-photos")
    page.locator("#monuments li[data-id=rond-point-e2e] button[data-act=snap]").click()
    page.wait_for_selector("#monuments li[data-id=rond-point-e2e] .snap-list li")
    mark = page.evaluate("window.circuitEditor.landmarks().find(m => m.id === 'rond-point-e2e')")
    said = page.inner_text("#monuments li[data-id=rond-point-e2e] .snap").replace(" ", " ")
    want = far["expected"]["candidates"][0]
    check(not mark["osm"] and mark["lat"] == gps["lat"] and "elle est gardée" in said and want["element"] in said and ("à %s m" % ("%.1f" % want["distance_m"]).replace(".", ",")) in said,
          "nothing within the uncertainty: the GPS place is kept and the candidate is shown with its distance (%s at %.1f m)" % (want["element"], want["distance_m"]))
    page.locator("#monuments li[data-id=rond-point-e2e] .snap-list button[data-el='%s']" % want["element"]).click()
    page.wait_for_function("(() => { const m = window.circuitEditor.landmarks().find(q => q.id === 'rond-point-e2e'); return m && m.osm === '%s'; })()" % want["element"])
    check(True, "the author takes the candidate anyway: the monument moves onto it")
    net.snap_body = json.dumps({"elements": []}).encode("utf-8")
    page.locator("#monuments li[data-id=rond-point-e2e] button[data-act=snap]").click()
    page.wait_for_function("document.querySelector('#monuments li[data-id=rond-point-e2e] .snap').textContent.includes('rien qui puisse')")
    check(page.evaluate("window.circuitEditor.landmarks()[0].osm") == want["element"], "nothing round it in OpenStreetMap: said so, the place stays as it was")
    net.snap_down = True
    page.locator("#monuments li[data-id=rond-point-e2e] button[data-act=snap]").click()
    page.wait_for_selector("#monuments li[data-id=rond-point-e2e] .snap .note.bad")
    check("Overpass" in page.inner_text("#monuments li[data-id=rond-point-e2e] .snap .note.bad"), "the servers down: said plainly, nothing moves")
    net.snap_down = False

    # A monument with its place, taken: it stands by itself on a course passing within 150 m, and the file carries its recipe.
    opened = page.evaluate("""async () => window.circuitEditor.useDepot(await (await navigator.storage.getDirectory()).getDirectoryHandle('depot'))""")
    frame_and_load(page)
    for lat, lon in WAYPOINTS:
        click_latlon(page, lat, lon)
    page.wait_for_function("window.circuitEditor.current.result && window.circuitEditor.current.result.ok", timeout=30000)
    asked = len(net.snap_calls)
    page.click("#tabbtn-objects")
    page.locator("#depot-list li[data-kind=stele_e2e] button[data-act=take]").click()
    page.wait_for_function("window.circuitEditor.depot.list.find(e => e.file === 'stele_e2e.json').packet.status === 'taken'")
    check(opened and len(net.snap_calls) == asked and page.evaluate("window.circuitEditor.landmarks().find(m => m.id === 'stele-e2e').osm") == "node/77",
          "a packet already placed by OpenStreetMap is taken as it is: nothing is asked again")
    page.wait_for_function("window.circuitEditor.state.objects.some(o => o.kind === 'stele_e2e')")
    placed = page.evaluate("window.circuitEditor.state.objects.filter(o => o.kind === 'stele_e2e').map(o => [o.lat, o.lon, o.heading])")
    check(len(placed) == 1 and abs(placed[0][0] - (lat0 + 0.0003)) < 1e-6 and abs(placed[0][1] - (lon0 + 0.0003)) < 1e-6 and placed[0][2] == 90,
          "a course passes within 150 m: the Factory's monument stands on it by itself, at its place and heading (%s)" % placed)
    page.click("#tabbtn-settings")
    page.fill("#f-name", "Circuit à la stèle")
    page.fill("#f-author", "e2e")
    out = page.evaluate("window.circuitEditor.prepareExport().then(o => [o.track.objects.items.filter(i => i[0] === 'stele_e2e').length, Object.keys((o.track.recipes || {}).kinds || {}), ((o.track.recipes || {}).kinds || {}).stele_e2e ? o.track.recipes.kinds.stele_e2e.by : ''])")
    check(out[0] == 1 and "stele_e2e" in out[1] and out[2] == "Chantrea Systems", "the circuit's file holds the monument and its recipe, credited to Chantrea Systems: %s" % out)
    page.click("#tabbtn-photos")
    check(page.locator("#monuments li[data-id=stele-e2e]").count() == 1 and "loin du tracé" not in page.inner_text("#monuments li[data-id=stele-e2e]"),
          "it is listed among the monuments near the course")
    shot(page, shots, "monument-factory-placed.png")
    page.locator("#monuments li[data-id=stele-e2e] button[data-act=forget]").click()
    page.wait_for_function("!window.circuitEditor.landmarks().some(m => m.id === 'stele-e2e')")
    check(page.evaluate("!!window.circuitEditor.recipes.local.stele_e2e"), "« Oublier »: the monument is forgotten from this computer, its recipe stays")

    # A monument of a traffic island: a few real metres from the road, and the game's world is 2.5 times smaller with
    # roads 11 m wide: at its exact place the road of the game would run over it. The editor stands it beside the carriageway.
    lat1, lon1 = WAYPOINTS[1]
    globe = factory_packet("globe_e2e", "Globe du carrefour", landmark={"id": "globe-e2e", "kind": "globe_e2e", "lat": lat1 + 0.00003, "lon": lon1, "heading": None,
                           "size": 1.0, "photo": "", "osm": "node/78", "added": "2026-12-05"},
                           position={"source_kind": "osm", "source": "node/78", "uncertainty_m": 2.0, "attribution": "© les contributeurs d'OpenStreetMap"},
                           parts=[{"t": "cyl", "at": [0.0, 0.0, 0.0], "size": [6.0, 0.5, 6.0], "color": "#c9c4b6", "top": 1.0, "sides": 16},
                                  {"t": "sphere", "at": [0.0, 0.5, 0.0], "size": [3.0, 3.0, 3.0], "color": "#2f6fb5", "sides": 12}])
    page.evaluate("""async ([name, text]) => { const box = await (await navigator.storage.getDirectory()).getDirectoryHandle('depot');
        const w = await (await box.getFileHandle(name, { create: true })).createWritable(); await w.write(text); await w.close();
        window.__said = []; new MutationObserver(() => window.__said.push(document.getElementById('toast').textContent))
          .observe(document.getElementById('toast'), { childList: true, subtree: true, characterData: true }); }""", ["globe_e2e.json", globe])
    page.click("#tabbtn-objects")
    page.click("#depot-read")
    page.locator("#depot-list li[data-kind=globe_e2e] button[data-act=take]").click()
    page.wait_for_function("window.circuitEditor.state.objects.some(o => o.kind === 'globe_e2e')", timeout=30000)
    page.wait_for_function("window.circuitEditor.monuments.road['globe-e2e'] && window.circuitEditor.monuments.road['globe-e2e'].moved > 1")
    road = page.evaluate("window.circuitEditor.monuments.road['globe-e2e']")
    ROOM_JS = """() => { const C = window.CircuitCore, E = window.circuitEditor, t = E.current.result.track, o = E.state.objects.find(q => q.kind === 'globe_e2e');
        const b = C.recipeBounds(E.recipes.local.globe_e2e);
        return [C.roadRoom(t, o, { w: b.max[0] - b.min[0], d: b.max[2] - b.min[2], cx: 0, cz: 0 }), C.distance(o.lat, o.lon, %r, %r), o.lat, o.lon]; }""" % (lat1 + 0.00003, lon1)
    room = page.evaluate(ROOM_JS)
    said = " | ".join(page.evaluate("window.__said")).replace("\u00a0", " ").replace("\u202f", " ")
    check(road["mine"] and road["room"] >= 1.49 and room[0] >= 1.49 and 5 < room[1] <= 45 and abs(road["moved"] - room[1]) < 0.1,
          "a monument whose place is on the road of the game is stood beside the carriageway by itself (%.1f m from its place, %.2f m of verge)" % (room[1], room[0]))
    check("écarté de la chaussée du jeu : Globe du carrefour" in said, "and the editor says so: %s" % said[-170:])
    page.click("#tabbtn-photos")
    row = page.locator("#monuments li[data-id=globe-e2e]")
    note = row.locator("small.aside").inner_text().replace("\u00a0", " ").replace("\u202f", " ")
    check("Posé à" in note and "m de sa place" in note and row.locator("button[data-act=offroad]").count() == 0, "the list of monuments says how far from its place it stands: %s" % note)
    page.evaluate("([lat, lon]) => { window.circuitEditor.map.setView([lat, lon], 19, { animate: false }); }", [lat1, lon1])
    page.wait_for_timeout(400)
    shot(page, shots, "monument-off-road.png")
    out = page.evaluate("window.circuitEditor.prepareExport().then(o => { const i = o.track.objects.items.find(q => q[0] === 'globe_e2e'); return [i[1], i[2], o.track.points.map(p => [p[0], p[2], p[3]])]; })")
    def axis_gap(x, z, pts):
        best = 1e9
        for k in range(len(pts)):
            (ax, az, w), (bx, bz, _) = pts[k], pts[(k + 1) % len(pts)]
            dx, dz = bx - ax, bz - az
            u = max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / ((dx * dx + dz * dz) or 1.0)))
            best = min(best, math.hypot(x - ax - dx * u, z - az - dz * u) - w / 2)
        return best
    gap = axis_gap(out[0], out[1], out[2])
    check(gap >= 3.0 + 1.49, "the circuit's file has it there: its centre %.2f m from the edge of the road (its plinth is 6 m wide)" % gap)
    # The course changes: the monument follows, still beside the road; nothing more is said.
    page.evaluate("window.__said.length = 0")
    WIDTH_JS = "(v) => { const el = document.getElementById('f-width'); el.value = v; ['input', 'change'].forEach((n) => el.dispatchEvent(new Event(n, { bubbles: true }))); }"
    page.evaluate(WIDTH_JS, "14")
    page.wait_for_function("window.circuitEditor.monuments.road['globe-e2e'] && window.circuitEditor.monuments.road['globe-e2e'].moved > %f" % (room[1] + 2))
    wide = page.evaluate(ROOM_JS)
    check(wide[0] >= 1.49 and wide[1] > room[1] + 2 and not any("écarté" in t for t in page.evaluate("window.__said")),
          "the road made 14 m wide: the monument steps back with its edge (%.1f m from its place), without another message" % wide[1])
    page.evaluate(WIDTH_JS, "11")
    page.wait_for_function("Math.abs(window.circuitEditor.monuments.road['globe-e2e'].moved - %f) < 0.2" % room[1])
    # Moved by the author onto the road: it stays where the author put it, said so, with a way out.
    page.evaluate("""([lat, lon]) => { const E = window.circuitEditor, i = E.state.objects.findIndex(q => q.kind === 'globe_e2e');
        E.state.objects[i] = Object.assign({}, E.state.objects[i], { lat: lat, lon: lon }); E.refresh(); }""", [lat1 - 0.00004, lon1 + 0.00003])
    page.click("#tabbtn-photos")
    held = page.evaluate(ROOM_JS)
    row = page.locator("#monuments li[data-id=globe-e2e]")
    check(held[0] < 0 and abs(held[2] - (lat1 - 0.00004)) < 1e-6 and "Sur la chaussée du jeu" in row.inner_text() and row.locator("button[data-act=offroad]").count() == 1,
          "moved onto the road by the author: it stays there, the list says « Sur la chaussée du jeu » and offers « Écarter de la route »")
    row.locator("button[data-act=offroad]").click()
    page.wait_for_function("window.circuitEditor.monuments.road['globe-e2e'].room >= 1.49")
    back = page.evaluate(ROOM_JS)
    check(back[0] >= 1.49 and abs(back[1] - room[1]) < 0.2 and page.locator("#monuments li[data-id=globe-e2e] small.aside").count() == 1, "« Écarter de la route »: back beside the carriageway")
    page.keyboard.press("Control+z")
    page.wait_for_function("window.circuitEditor.monuments.road['globe-e2e'].room < 0")
    check(abs(page.evaluate(ROOM_JS)[2] - (lat1 - 0.00004)) < 1e-6, "Ctrl+Z puts it back where the author had it")
    page.locator("#monuments li[data-id=globe-e2e] button[data-act=forget]").click()
    page.wait_for_function("!window.circuitEditor.landmarks().some(m => m.id === 'globe-e2e')")

    # The disk unplugged: the box is said to be absent, the rest of the editor goes on; plugged in again, « Relire » finds it.
    page.click("#tabbtn-objects")
    page.evaluate("async () => { await (await navigator.storage.getDirectory()).removeEntry('depot', { recursive: true }); }")
    page.click("#depot-read")
    page.wait_for_function("window.circuitEditor.depot.state === 'away'")
    check("absente" in page.inner_text("#depot-status") and page.locator("#depot-list li").count() == 0 and page.locator("#obj-make").is_enabled(),
          "the box gone (the disk unplugged): said so, nothing listed, the editor works on")
    page.click("#clear")
    # A monument kept here whose recipe was deleted since: it is no longer placed, said so, and can be forgotten.
    page.evaluate("() => { const r = JSON.parse(localStorage.getItem('circuit-editor.recipes')); delete r.rond_point_e2e; localStorage.setItem('circuit-editor.recipes', JSON.stringify(r)); }")
    page.reload()
    page.wait_for_function("window.circuitEditor && window.circuitEditor.map")
    if page.locator("#draft").is_visible():
        page.click("#draft-ignore")
    page.click("#tabbtn-photos")
    row = page.locator("#monuments li[data-id=rond-point-e2e]")
    gone = row.inner_text().replace("\u00a0", " ") if row.count() else ""
    check("n'est plus dans la bibliothèque" in gone and row.locator("button[data-act=snap]").count() == 0, "a kept monument whose recipe was deleted: said so, no longer placed (%s)" % " ".join(gone.split()))
    row.locator("button[data-act=forget]").click()
    page.wait_for_function("window.circuitEditor.landmarks().length === 0")
    check(page.locator("#monuments li[data-id=rond-point-e2e]").count() == 0, "and « Oublier » takes it off this computer")
    page.evaluate("['circuit-editor.recipes', 'circuit-editor.landmarks', 'circuit-editor.monument-osm'].forEach((k) => localStorage.removeItem(k))")
    page.close()


def update_run(context, net, errors, base, shots):
    """Published circuits brought up to this computer's recipes in one click: after « Prendre », and under « Circuits publiés »."""
    print("Published circuits updated with a newer recipe, in one click")
    saved_files, net.github_files, net.github_conflict_once = net.github_files, {}, False
    page = new_page(context, errors, base, 1280, 800)
    page.evaluate("['circuit-editor.recipes', 'circuit-editor.landmarks'].forEach((k) => localStorage.removeItem(k))")
    page.close()
    page = new_page(context, errors, base, 1280, 800)
    # Three circuits on the "site": one with an older scooter, one with a newer one, one without recipes.
    stage = (HERE / "fixtures" / "sample-stage.cambotrack.json").read_text(encoding="utf-8")
    texts = page.evaluate("""(src) => { const C = window.CircuitCore, part = (h) => ({ t: 'box', at: [0, 0, 0], size: [1, h, 0.5], color: '#4c4345' });
        const make = (id, updated, h) => { const t = JSON.parse(src); t.id = id; t.name = 'Circuit ' + id;
          if (updated) { t.objects = { v: 1, made: '2026-12-01T00:00:00Z', items: [['scooter_e2e', 5, -8, 90, 1]] };
            t.recipes = { v: 1, kinds: { scooter_e2e: C.cleanRecipe({ name: 'Vieux scooter', hit: 'body', parts: [part(h)], by: 'Chantrea Systems', updated: updated }) } }; }
          return C.serializeTrack(t); };
        const tracks = [make('old-one', '2026-12-01T00:00:00Z', 1.2), make('new-one', '2026-12-09T00:00:00Z', 1.4), make('plain-one', '', 0)];
        const entry = (text, when) => { const t = JSON.parse(text); return Object.assign(C.catalogEntry(t, [10.5, 104.1, 10.6, 104.2], when)); };
        let cat = null;
        tracks.forEach((text, i) => { cat = C.updateCatalog(cat, entry(text, '2026-12-0' + (i + 1) + 'T00:00:00Z'), '2026-12-03T00:00:00Z'); });
        return tracks.concat([C.serializeCatalog(cat)]); }""", stage)
    for name, text in zip(["tracks/old-one.cambotrack.json", "tracks/new-one.cambotrack.json", "tracks/plain-one.cambotrack.json", "tracks/index.json"], texts):
        data = text.encode("utf-8")
        net.github_files[name] = (hashlib.sha1(data).hexdigest(), data)
    before = {k: v[1].decode("utf-8") for k, v in net.github_files.items()}
    page.click("#tabbtn-send")
    page.fill("#f-token", FAKE_TOKEN)

    # « Prendre » a scooter of the Factory (5 Dec.): the circuit with the older one is offered at once, the newer one is left alone.
    page.click("#tabbtn-objects")
    page.evaluate(DEPOT_JS, [["scooter_e2e.json", factory_packet("scooter_e2e", "Scooter de la Factory"), None]])
    page.wait_for_selector("#depot-list li[data-kind=scooter_e2e] button[data-act=take]")
    net.github_log = []
    page.locator("#depot-list li[data-kind=scooter_e2e] button[data-act=take]").click()
    page.wait_for_function("window.circuitEditor.offers.depot.state === 'ready'", timeout=30000)
    offer = page.inner_text("#depot-offer").replace(" ", " ").replace(" ", " ")
    found = page.evaluate("window.circuitEditor.offers.depot.found.map(c => c.id)")
    check(found == ["old-one"] and "Un circuit publié a une version plus ancienne" in offer and "Circuit old-one — Scooter de la Factory" in offer
          and page.locator("#depot-offer button[data-act=update]").inner_text().replace(" ", " ") == "Mettre à jour « Circuit old-one »"
          and all(m == "GET" for m, _, _, _, _ in net.github_log),
          "« Prendre »: the published circuit with an older version is offered at once, nothing written yet (%s)" % found)
    shot(page, shots, "update-offer.png")
    net.github_log = []
    page.locator("#depot-offer button[data-act=update]").click()
    page.wait_for_function("window.circuitEditor.offers.depot.state === 'done'", timeout=30000)
    writes = [(m, p.split("/contents/")[-1], json.loads(b)["message"]) for m, p, _, _, b in net.github_log if m != "GET"]
    check([(m, p) for m, p, _ in writes] == [("PUT", "tracks/old-one.cambotrack.json"), ("PUT", "tracks/index.json")]
          and writes[0][2] == "Custom tracks: update old-one (newer recipe: scooter_e2e)" and writes[1][2] == "Custom tracks: catalogue entry for old-one",
          "one click: the circuit's file, then the catalogue (%s)" % [w[2] for w in writes])
    a, b = json.loads(before["tracks/old-one.cambotrack.json"]), json.loads(net.github_files["tracks/old-one.cambotrack.json"][1])
    mine = page.evaluate("window.circuitEditor.recipes.local.scooter_e2e")
    ra, rb = a.pop("recipes"), b.pop("recipes")
    check(rb == {"v": 1, "kinds": {"scooter_e2e": mine}} and ra != rb and a == b and b["hash"] == hashlib.sha256(canonical_text(b).encode("utf-8")).hexdigest(),
          "the file carries the Factory's recipe; nothing else changed, the hash stays right")
    check(net.github_files["tracks/new-one.cambotrack.json"][1].decode("utf-8") == before["tracks/new-one.cambotrack.json"],
          "the circuit with a newer version is not touched")
    ca, cb = json.loads(before["tracks/index.json"]), json.loads(net.github_files["tracks/index.json"][1])
    moved = [e["id"] for e, f in zip(ca["tracks"], cb["tracks"]) if e != f]
    check(moved == ["old-one"] and cb["tracks"][0]["updated"] > ca["tracks"][0]["updated"] and dict(cb["tracks"][0], updated="") == dict(ca["tracks"][0], updated="")
          and cb["updated"] == cb["tracks"][0]["updated"], "the catalogue: only that circuit is dated anew, so the games offer it as an update")
    done = page.inner_text("#depot-offer").replace(" ", " ").replace(" ", " ")
    check("« Circuit old-one » est mis à jour" in done and "Actualiser" in done, "it says so, and what to do in the game")

    # « Circuits publiés »: everything is up to date now.
    page.click("#tabbtn-send")
    page.click("#published-load")
    page.wait_for_function("window.circuitEditor.offers.published.state === 'none'", timeout=30000)
    check("Tous les circuits publiés ont les recettes de cet ordinateur" in page.inner_text("#published-offer").replace(" ", " ")
          and page.locator("#published li.stale").count() == 0, "« Circuits publiés »: nothing older left")
    # The scooter retouched in the workshop (a later date): both circuits are behind now, marked in the list, updated together.
    page.evaluate("() => { const r = window.circuitEditor.recipes; r.set.scooter_e2e = Object.assign({}, r.local.scooter_e2e, { name: 'Scooter retouché', updated: '2026-12-10T09:00:00Z' }); }")
    page.click("#published-load")
    page.wait_for_function("window.circuitEditor.offers.published.state === 'ready'", timeout=30000)
    check(sorted(page.evaluate("window.circuitEditor.offers.published.found.map(c => c.id)")) == ["new-one", "old-one"] and page.locator("#published li.stale").count() == 2
          and "Recette plus récente sur cet ordinateur : Scooter retouché" in page.inner_text("#published").replace(" ", " ")
          and page.locator("#published-offer button[data-act=update]").inner_text() == "Mettre à jour les 2 circuits",
          "a recipe retouched on this computer: the two circuits are marked, one button for both")
    shot(page, shots, "update-published.png")
    net.github_log = []
    page.locator("#published-offer button[data-act=update]").click()
    page.wait_for_function("window.circuitEditor.offers.published.state === 'done'", timeout=30000)
    writes = [p.split("/contents/")[-1] for m, p, _, _, _ in net.github_log if m == "PUT"]
    names = [json.loads(net.github_files[p][1])["recipes"]["kinds"]["scooter_e2e"]["name"] for p in ("tracks/old-one.cambotrack.json", "tracks/new-one.cambotrack.json")]
    check(sorted(writes[:2]) == ["tracks/new-one.cambotrack.json", "tracks/old-one.cambotrack.json"] and writes[2:] == ["tracks/index.json"] and names == ["Scooter retouché"] * 2
          and "2 circuits sont mis à jour" in page.inner_text("#published-offer").replace(" ", " ") and page.locator("#published li.stale").count() == 0,
          "both sent, then the catalogue once; the list is read again (%s)" % writes)

    # Without the token: said plainly, nothing asked of GitHub.
    page.fill("#f-token", "")
    page.click("#tabbtn-objects")
    page.evaluate("document.getElementById('depot-done-box').open = true")
    net.github_log = []
    page.locator("#depot-done li[data-kind=scooter_e2e] button[data-act=circuits]").click()
    page.wait_for_function("window.circuitEditor.offers.depot.state === 'error'")
    check("jeton GitHub" in page.inner_text("#depot-offer") and not net.github_log, "without the token: said where to paste it, nothing asked of GitHub")
    # The test's scooter leaves the library, as it found it (the language runs count names left in French).
    page.evaluate("localStorage.removeItem('circuit-editor.recipes')")
    page.close()
    net.github_files = saved_files


def outage_run(context, net, errors, base, shots):
    print("Services down")
    net.overpass_down = {"overpass-api.de", "maps.mail.ru", "overpass.openstreetmap.fr"}
    page = new_page(context, errors, base, 1280, 800)
    forget_roads(page)
    page.evaluate("(pts) => window.circuitEditor.map.fitBounds(pts, { padding: [170, 170], animate: false })", [list(w) for w in WAYPOINTS])
    page.wait_for_function("document.getElementById('load-roads').textContent.includes('Charger')")
    calls = len(net.overpass_calls)
    page.click("#load-roads")
    page.wait_for_function("document.getElementById('toast').textContent.includes('surchargés')", timeout=20000)
    check(len(net.overpass_calls) == calls + 6, "Overpass down everywhere: the three servers are tried on the view, then on its first quarter, then a message in French")
    check(not page.locator("#load-roads").is_disabled(), "the button comes back for another try")
    shot(page, shots, "desktop-overpass-down.png")
    page.close()


def chrome_run(context, net, errors, base, shots):
    print("The menu bar, the command search, the shortcuts, the steps")
    net.overpass_down = set()
    page = new_page(context, errors, base, 1280, 800)
    sp = lambda t: t.replace("\u202f", " ").replace("\u00a0", " ")
    page.click(".mb-btn[data-menu=file]")
    items = page.evaluate("Array.from(document.querySelectorAll('.mb-pop .mi')).map(b => [b.textContent, b.disabled])")
    labels = [i[0] for i in items]
    check(any("Ouvrir un fichier" in l for l in labels) and any("Télécharger" in l and d for l, d in items),
          "« Fichier » lists open, keep, download… and download waits for a course (%d items)" % len(items))
    page.hover(".mb-btn[data-menu=view]")
    check(page.locator(".mb-pop").count() == 1 and "Fond : satellite" in sp(page.inner_text(".mb-pop")), "the pointer moves from one menu to the next")
    page.keyboard.press("Escape")
    check(page.locator(".mb-pop").count() == 0, "Échap closes the menu")
    frame_and_load(page)
    check(page.locator("#welcome").is_hidden(), "no first steps once roads are loaded")
    check("poser le départ" in sp(page.inner_text("#maphint")) and page.locator("#road-legend").is_visible(),
          "roads loaded: the map says where to click, and what the road colours mean")
    for lat, lon in WAYPOINTS:
        click_latlon(page, lat, lon)
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 4")
    page.wait_for_function("document.getElementById('tabbtn-trace').classList.contains('done')")
    check(page.locator("#maphint").is_hidden(), "with a course, no more hint on the map")
    page.click("#wp-box summary")
    rows = page.evaluate("Array.from(document.querySelectorAll('#wp-list li')).map(li => li.querySelector('.d').textContent)")
    check(len(rows) == 4 and rows[0] == "départ" and "de jeu" in rows[3], "the list of waypoints, each where it is along the course (%s)" % sp(", ".join(rows)))
    page.locator("#wp-list li").nth(3).locator("button.del").click()
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 3")
    page.keyboard.press("Control+z")
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 4")
    check(True, "« Retirer » in the list takes a waypoint out, Ctrl+Z puts it back")
    check(not page.locator("#tabbtn-settings").evaluate("b => b.classList.contains('done')"), "the course is ticked, the settings wait for a name")
    # A right click on the map: what can be done there; Échap closes it, a click elsewhere too, without a waypoint.
    x, y = page.evaluate("""(ll) => { const p = window.circuitEditor.map.latLngToContainerPoint(ll), r = document.getElementById('map').getBoundingClientRect();
        return [r.left + p.x, r.top + p.y]; }""", list(WAYPOINTS[1]))
    page.mouse.click(x + 40, y + 40, button="right")
    page.wait_for_selector("#mapmenu:not([hidden])")
    said = page.inner_text("#mapmenu")
    check("Ajouter un point de passage ici" in said and "Copier les coordonnées" in said, "a right click on the map offers what can be done there")
    page.mouse.click(x + 300, y + 200)
    check(page.locator("#mapmenu").is_hidden() and page.evaluate("window.circuitEditor.state.waypoints.length") == 4,
          "a click elsewhere closes it and adds no point")
    page.fill("#bar-name", "Nom dans la barre")
    check(page.input_value("#f-name") == "Nom dans la barre" and page.input_value("#f-id") == "nom-dans-la-barre",
          "the name typed in the bar is the circuit's, and its identifier follows")
    page.wait_for_function("document.getElementById('tabbtn-settings').classList.contains('done')")
    check(page.locator("#bar-download").is_enabled(), "with a course, « Télécharger » of the bar is ready")
    page.click("#tabbtn-send")
    check(sp(page.inner_text("#send-ready")).startswith("✓ Prêt : Nom dans la barre"), "the send step says the circuit is ready, by its name")
    page.keyboard.press("Control+k")
    page.wait_for_selector("#palette-veil:not([hidden])")
    page.keyboard.type("satel")
    found = sp(page.inner_text("#palette-list"))
    page.keyboard.press("Enter")
    sat = page.evaluate("(() => { let on = false; window.circuitEditor.map.eachLayer(l => { if (l._url && l._url.includes('arcgisonline')) on = true; }); return on; })()")
    check("Fond : satellite" in found and sat and page.locator("#palette-veil").is_hidden(),
          "Ctrl+K, « satel », Entrée: the satellite view, and the search closes")
    page.keyboard.press("?")
    page.wait_for_selector("#keys-veil:not([hidden])")
    keys = page.inner_text("#keys-table")
    check("Ctrl+K" in keys and "Télécharger le fichier" in keys and "clic droit" in keys, "« ? » shows the sheet of shortcuts")
    shot(page, shots, "desktop-keys.png")
    page.keyboard.press("Escape")
    page.click("#tabbtn-trace")
    page.click("#tab-trace .stepnav .next")
    check(page.locator("#tab-settings").is_visible(), "« Suivant : Réglages » at the foot of the course's step")
    page.keyboard.press("4")
    check(page.locator("#tab-photos").is_visible(), "a figure goes to its step (4: Photos)")
    page.keyboard.press("p")
    page.wait_for_function("document.getElementById('panel').offsetWidth === 0")
    check(True, "P hides the panel: the map takes the whole window")
    page.keyboard.press("p")
    page.wait_for_function("document.getElementById('panel').offsetWidth > 0")
    page.wait_for_function("document.getElementById('bar-saved').textContent.includes('Brouillon gardé')")
    check(True, "the bar says when the drawing in progress was last kept")
    page.keyboard.press("Control+s")
    page.wait_for_function("document.getElementById('toast').textContent.includes('Mes circuits')", timeout=10000)
    check(True, "Ctrl+S keeps the circuit in « Mes circuits »")
    page.wait_for_function("document.querySelectorAll('#circuits .sketch path').length >= 1")
    d = page.evaluate("document.querySelector('#circuits .sketch path').getAttribute('d')")
    check(d.count("L") > 20 and d.endswith("Z"), "« Mes circuits » shows the shape of the loop (%d points)" % (d.count("L") + 1))
    shot(page, shots, "desktop-menubar.png")
    page.click("#clear")
    page.wait_for_selector("#toast .toast-act")
    page.click("#toast .toast-act")
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 4")
    check(True, "« Tout effacer »: the message carries « Annuler », and it brings the course back")
    page.click("#tabbtn-objects")
    page.click("#obj-lib .otile[data-kind=palm_a]")
    page.keyboard.press("Escape")
    check(page.locator("#obj-recent .otile[data-kind=palm_a]").count() == 1, "an object picked goes into « Utilisés récemment »")
    page.click("#clear")
    page.close()


def workshop_texts(page):
    """Opens the workshop, adds a part, asks to close: its texts are shown in the page's language."""
    page.click("#obj-make")
    page.wait_for_selector("#rc-veil:not([hidden])")
    page.click("#rc-add button[data-shape=cyl]")
    page.click("#rc-save")                 # no name: asked for
    page.click("#rc-close")
    page.wait_for_selector("#rc-ask:not([hidden])")
    page.click("#rc-ask-yes")


def factory_texts(page, net):
    """The drop box with a packet of each state, a refusal being asked about and a monument's search open: their
    texts are shown in the page's language."""
    far = json.loads((HERE / "fixtures" / "geo" / "monument_hors_incertitude.json").read_text(encoding="utf-8"))
    net.snap_body = json.dumps(far["input"]["overpass_response"]).encode("utf-8")
    mark = lambda i, osm: {"id": i, "kind": i.replace("-", "_"), "lat": 11.0, "lon": 104.5, "heading": None, "size": 1.0, "photo": "", "osm": osm, "added": "2026-12-05"}
    pos = lambda kind, u: {"source_kind": kind, "source": "essai", "uncertainty_m": u, "attribution": None}
    state = lambda text, status: json.dumps(dict(json.loads(text), status=status, taken={"date": "2026-12-05T09:00:00Z", "note": "Dit à la Factory."}), indent=1, ensure_ascii=False)
    files = [["texte_gps.json", factory_packet("texte_gps", "Monument d'essai", landmark=mark("texte-gps", None), position=pos("gps", 5.0)), ""],
             ["texte_osm.json", factory_packet("texte_osm", "Monument déjà recalé", landmark=mark("texte-osm", "node/300"), position=pos("osm", 2.0)), ""],
             ["texte_main.json", factory_packet("texte_main", "Monument posé à la main", landmark=mark("texte-main", None), position=pos("manual", 1.0)), ""],
             ["texte_seul.json", factory_packet("texte_seul", "Objet seul", parts=[{"t": "box", "at": [0.0, 0.0, 0.0], "size": [1.0, 1.0, 1.0], "color": "#c92a2a"}] * 230), ""],
             ["texte_pris.json", state(factory_packet("texte_pris", "Objet pris"), "taken"), ""],
             ["texte_refus.json", state(factory_packet("texte_refus", "Objet refusé"), "refused"), ""],
             ["pas_un_paquet.json", '{"hello": 1}', ""]]
    page.click("#tabbtn-objects")
    page.evaluate(DEPOT_JS, files)
    page.locator("#depot-list li[data-kind=texte_gps] button[data-act=take]").click()
    page.wait_for_function("window.circuitEditor.depot.list.find(e => e.file === 'texte_gps.json').packet.status === 'taken'", timeout=30000)
    page.locator("#depot-list li[data-kind=texte_seul] button[data-act=refuse]").click()
    page.wait_for_selector("#depot-list li[data-kind=texte_seul] input.why")
    page.click("#tabbtn-photos")
    page.locator("#monuments li[data-id=texte-gps] button[data-act=snap]").click()
    page.wait_for_selector("#monuments li[data-id=texte-gps] .snap-list li")
    page.locator("#monuments li[data-id=texte-gps] button[data-act=line]").click()
    page.locator("#monuments li[data-id=texte-gps] .snap-list button").first.click()
    page.wait_for_function("window.circuitEditor.landmarks().some(m => m.id === 'texte-gps' && m.osm)")
    page.locator("#monuments li[data-id=texte-gps] button[data-act=back]").click()
    page.wait_for_function("window.circuitEditor.landmarks().some(m => m.id === 'texte-gps' && !m.osm)")
    page.click("#tabbtn-objects")
    # What is said of a monument stood beside the carriageway (shown only with a course passing by it).
    road_texts = ["Monument écarté de la chaussée du jeu : Monument d'essai. À sa place exacte, la route du jeu passerait dessus.",
                  "Monuments écartés de la chaussée du jeu : Monument d'essai, Monument d'essai. À leur place exacte, la route du jeu passerait dessus.",
                  "Monument connu posé : Monument d'essai. Un clic droit dessus le retire de ce circuit. Monument écarté de la chaussée du jeu : Monument d'essai. À sa place exacte, la route du jeu passerait dessus.",
                  "Monuments connus posés : Monument d'essai, Monument d'essai. Un clic droit dessus le retire de ce circuit. Monuments écartés de la chaussée du jeu : Monument d'essai, Monument d'essai. À leur place exacte, la route du jeu passerait dessus.",
                  "Sur la chaussée du jeu.", "Sur la chaussée du jeu, et pas de place libre à moins de 45 m : déplacez-le à la main.",
                  "Posé à 15,2 m de sa place, au bord de la chaussée : à sa place exacte, la route du jeu passerait dessus.", "Écarter de la route"]
    told = page.evaluate("(list) => list.map((t) => window.circuitEditor.tr(t))", road_texts)
    left = [a for a, b in zip(road_texts, told) if a == b or "chaussée" in b or "passerait" in b]
    check(not left, "a monument stood beside the carriageway: its texts are in the page's language (%s)" % (left or told[0][:70]))


def lang_run(context, net, errors, base, shots):
    print("Languages: English and Khmer")
    net.overpass_down = set()
    page = context.new_page()
    page.set_viewport_size({"width": 1280, "height": 800})
    page.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.goto(base + PAGE + "?lang=en")
    page.wait_for_function("window.circuitEditor && window.circuitEditor.map")
    if page.locator("#draft").is_visible():
        page.click("#draft-ignore")
    check(page.evaluate("document.documentElement.lang") == "en" and page.inner_text(".mb-btn[data-menu=file]") == "File",
          "?lang=en: the page is in English (menu « %s »)" % page.inner_text(".mb-btn[data-menu=file]"))
    page.evaluate("(pts) => window.circuitEditor.map.fitBounds(pts, { padding: [170, 170], animate: false })", [list(w) for w in WAYPOINTS])
    page.wait_for_timeout(300)
    page.click("#load-roads")
    page.wait_for_function("window.circuitEditor.graph.ways.length > 0", timeout=20000)
    for lat, lon in WAYPOINTS:
        click_latlon(page, lat, lon)
    page.wait_for_function("window.circuitEditor.state.waypoints.length === 4")
    page.wait_for_function("window.circuitEditor.current.result && window.circuitEditor.current.result.ok", timeout=30000)
    summary = page.inner_text("#summary")
    check("Boucle" not in summary and "de jeu" not in summary, "the course is summed up in English (%s)" % summary.replace(" ", " "))
    for tab in ["settings", "relief", "photos", "objects", "send", "trace"]:
        page.click("#tabbtn-" + tab)
    page.click("#tabbtn-objects")
    first = page.inner_text("#obj-lib .otile >> nth=0")
    check(first and "Maison" not in first, "the library's objects carry English names (%s)" % first)
    workshop_texts(page)
    factory_texts(page, net)
    check("Drop box" in page.inner_text("#depot-status") and page.locator("#depot-list li[data-kind=texte_osm] button[data-act=take]").inner_text() == "Take",
          "the drop box is in English (%s)" % page.inner_text("#depot-status").replace("\u00a0", " "))
    check("part" in page.evaluate("document.getElementById('rc-figures').textContent") and page.evaluate("document.getElementById('rc-part-title').textContent") == "2. Cylinder",
          "the workshop is in English (%s)" % page.evaluate("document.getElementById('rc-figures').textContent").replace("\u00a0", " "))
    page.keyboard.press("?")
    page.keyboard.press("Escape")
    page.click(".mb-btn[data-menu=file]")
    page.keyboard.press("Escape")
    missing = page.evaluate("window.circuitEditor.i18nMissing()")
    check(len(missing) <= 3, "English: %d texts left in French%s" % (len(missing), (" (" + " | ".join(missing[:8]) + ")") if missing else ""))
    if os.environ.get("I18N_DUMP"):
        json.dump(missing, open(os.environ["I18N_DUMP"] + ".en.json", "w"), ensure_ascii=False, indent=0)
    shot(page, shots, "desktop-english.png")
    # The language picker: the page comes back in Khmer with the drawing as it was.
    page.select_option("#bar-lang", "km")
    page.wait_for_function("window.circuitEditor && window.circuitEditor.lang === 'km' && window.circuitEditor.state.waypoints.length === 4", timeout=30000)
    check(page.locator("#draft").is_hidden(), "the picker switches to Khmer and the drawing comes back without asking")
    menu = page.inner_text(".mb-btn[data-menu=file]")
    check(re.search("[ក-៿]", menu) is not None, "the menus are in Khmer (%s)" % menu)
    page.wait_for_function("window.circuitEditor.current.result && window.circuitEditor.current.result.ok", timeout=30000)
    for tab in ["settings", "relief", "photos", "objects", "send", "trace"]:
        page.click("#tabbtn-" + tab)
    page.click("#tabbtn-objects")
    workshop_texts(page)
    factory_texts(page, net)
    page.keyboard.press("?")
    page.keyboard.press("Escape")
    missing = page.evaluate("window.circuitEditor.i18nMissing()")
    check(len(missing) <= 3, "Khmer: %d texts left in French%s" % (len(missing), (" (" + " | ".join(missing[:8]) + ")") if missing else ""))
    if os.environ.get("I18N_DUMP"):
        json.dump(missing, open(os.environ["I18N_DUMP"] + ".km.json", "w"), ensure_ascii=False, indent=0)
    page.click("#tabbtn-trace")
    shot(page, shots, "desktop-khmer.png")
    page.select_option("#bar-lang", "fr")
    page.wait_for_function("window.circuitEditor && window.circuitEditor.lang === 'fr'", timeout=30000)
    check(page.inner_text(".mb-btn[data-menu=file]") == "Fichier", "and back to French")
    page.evaluate("""async () => { ['circuit-editor.recipes', 'circuit-editor.landmarks', 'circuit-editor.monument-osm'].forEach((k) => localStorage.removeItem(k));
        try { await (await navigator.storage.getDirectory()).removeEntry('depot', { recursive: true }); } catch (e) {} }""")
    page.click("#clear")
    page.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--browser", choices=["webkit", "chrome", "chromium"])
    ap.add_argument("--screenshots", metavar="DIR")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()

    server = serve()
    base = "http://127.0.0.1:%d" % server.server_address[1]
    net = Network()
    errors = []
    with sync_playwright() as p, tempfile.TemporaryDirectory() as tmp:
        browser, name = launch(p, args.browser)
        print("Browser: %s %s" % (name, browser.version))
        context = browser.new_context(accept_downloads=True, locale="fr-FR")
        context.route("**/*", net.handle)
        collect = os.environ.get("CIRCUIT_I18N_COLLECT")   # a file: every French text the pages show goes there
        if collect:
            context.add_init_script("window.__i18nCollect = true;")
        try:
            target = desktop_run(context, net, errors, base, args.screenshots, tmp)
            reopen_run(context, net, errors, base, args.screenshots, target)
            draft_run(context, net, errors, base, args.screenshots)
            library_run(context, net, errors, base, args.screenshots)
            chrome_run(context, net, errors, base, args.screenshots)
            photos_run(context, net, errors, base, args.screenshots, tmp)
            photos_first_run(context, net, errors, base, args.screenshots)
            relief_wait_run(context, net, errors, base, args.screenshots)
            ab_run(context, net, errors, base, args.screenshots)
            gps_run(context, net, errors, base, args.screenshots, tmp)
            libsearch_run(context, net, errors, base, args.screenshots)
            recipes_run(context, net, errors, base, args.screenshots, tmp)
            factory_run(context, net, errors, base, args.screenshots)
            update_run(context, net, errors, base, args.screenshots)
            outage_run(context, net, errors, base, args.screenshots)
            lang_run(context, net, errors, base, args.screenshots)
        finally:
            if collect:
                page = context.new_page()
                page.goto(base + PAGE)
                page.wait_for_timeout(800)
                seen = page.evaluate("JSON.parse(localStorage.getItem('circuit-editor.i18n-seen') || '[]')")
                with open(collect, "w", encoding="utf-8") as f:
                    json.dump(sorted(seen), f, ensure_ascii=False, indent=0)
                print("i18n: %d texts -> %s" % (len(seen), collect))
            context.close()
            browser.close()
            server.shutdown()
    print("Whole run")
    # A refused request shows in the console: the mocked 401, 409, 429 and 504 are expected there.
    expected = ("status of 401", "status of 409", "status of 429", "status of 504", "status of 404")
    real = [e for e in errors if not any(x in e for x in expected)]
    check(not real, "no error in the console (%s)" % (real[:3] or "none"))
    check(not net.unexpected, "no request to an unexpected host (%s)" % (net.unexpected[:3] or "none"))
    failed = [w for ok, w in checks if not ok]
    print("%d checks, %d failed" % (len(checks), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
