// A GPS track (GeoJSON, GPX) opened as a course (core, section 17): the file
// read, the track laid on the roads, its out and backs left out, the stretches
// it runs off the roads found. Hand-made roads near Kampot, and the recorded
// roads of Angkor; never a real track (the site is public).
import test from 'node:test';
import assert from 'node:assert/strict';
import { loadCore, graphOf, plain, SMALL_FIXTURE, SAMPLES, routeThrough } from './helpers.mjs';

const C = loadCore();
const ALL = C.DEFAULT_ALLOWED.slice();
const near = (a, b, tol, msg) => assert.ok(Math.abs(a - b) <= tol, `${msg ?? ''} ${a} is not within ${tol} of ${b}`);

// Metres east and north of a point near Kampot.
const LAT = 10.6, LON = 104.18, M = C.metersPerDegree(LAT);
const ll = (x, y) => [LAT + y / M.lat, LON + x / M.lon];
const xy = (lat, lon) => [(lon - LON) * M.lon, (lat - LAT) * M.lat];

// Overpass answer from ways given as lists of [x, y] (shared points are one node).
function roads(ways) {
  const ids = new Map(), elements = [];
  const id = ([x, y]) => {
    const k = x + ',' + y;
    if (!ids.has(k)) {
      ids.set(k, ids.size + 1);
      const [lat, lon] = ll(x, y);
      elements.push({ type: 'node', id: ids.get(k), lat, lon });
    }
    return ids.get(k);
  };
  ways.forEach((w, i) => elements.push({ type: 'way', id: 1000 + i, nodes: w.pts.map(id), tags: { highway: w.cls || 'residential' } }));
  const g = C.createGraph();
  C.addOverpass(g, { elements });
  return g;
}
const line = (pts, step = 100) => {                 // a polyline with a node every `step` metres at most
  const out = [pts[0]];
  for (let i = 1; i < pts.length; i++) {
    const [ax, ay] = pts[i - 1], [bx, by] = pts[i], n = Math.max(1, Math.ceil(Math.hypot(bx - ax, by - ay) / step));
    for (let k = 1; k <= n; k++) out.push([Math.round(ax + (bx - ax) * k / n), Math.round(ay + (by - ay) * k / n)]);
  }
  return out;
};

// A recorded track along a polyline of [x, y]: a fix every `every` metres, off by up to `noise` metres.
function track(pts, every = 8, noise = 4, seed = 7) {
  let s = seed;
  const rnd = () => ((s = (s * 1103515245 + 12345) % 2147483648) / 2147483648) * 2 - 1;
  const lat = [], lon = [];
  for (let i = 1; i < pts.length; i++) {
    const [ax, ay] = pts[i - 1], [bx, by] = pts[i], n = Math.max(1, Math.round(Math.hypot(bx - ax, by - ay) / every));
    for (let k = i === 1 ? 0 : 1; k <= n; k++) {
      const [a, b] = ll(ax + (bx - ax) * k / n + noise * rnd(), ay + (by - ay) * k / n + noise * rnd());
      lat.push(a); lon.push(b);
    }
  }
  return { lat, lon };
}
const courseXY = (r) => r.route.line.lat.map((a, i) => xy(a, r.route.line.lon[i]));

// A square of 400 m with a dead end of 200 m going south from the middle of its south side.
//
//   (0,400) ------------ (400,400)
//      |                     |
//   (0,0) ---- (200,0) ---- (400,0)
//                 |
//              (200,-200)   dead end
const SQUARE = roads([
  { pts: line([[0, 0], [200, 0], [400, 0], [400, 400], [0, 400], [0, 0]]) },
  { pts: line([[200, 0], [200, -200]]) },
]);

test('a loop recorded on the roads becomes a loop on them, through a few waypoints', () => {
  const t = track([[30, 0], [400, 0], [400, 400], [0, 400], [0, 0], [-0, 0]]);
  const r = C.gpsCourse(SQUARE, t.lat, t.lon, ALL);
  assert.equal(r.ok, true);
  assert.equal(r.kind, 'loop');                         // its ends 30 m apart
  near(r.route.length, 1600, 10, 'round the square');
  assert.ok(r.waypoints.length >= 3 && r.waypoints.length <= 8, `${r.waypoints.length} waypoints`);
  assert.deepEqual(plain(r.off), []);
  assert.equal(r.spurs.length, 0);
  courseXY(r).forEach(([x, y]) => assert.ok(y > -2, `the course does not go down the dead end (${x}, ${y})`));
  // The waypoints are those of the editor: snapped to the roads ({ lat, lon, edge, t }).
  r.waypoints.forEach((w) => assert.deepEqual(Object.keys(w), ['lat', 'lon', 'edge', 't']));
  // Rebuilt from its waypoints alone, the course is the same.
  assert.equal(C.buildRoute(SQUARE, r.waypoints, 'loop', ALL).length, r.route.length);
  // Opened twice, the same waypoints.
  assert.deepEqual(plain(C.gpsCourse(SQUARE, t.lat, t.lon, ALL).waypoints), plain(r.waypoints));
});

test('out and back down a dead end is left out, and said', () => {
  const t = track([[30, 0], [200, 0], [200, -200], [200, 0], [400, 0], [400, 400], [0, 400], [0, 0]]);
  const r = C.gpsCourse(SQUARE, t.lat, t.lon, ALL);
  assert.equal(r.ok, true);
  assert.equal(r.kind, 'loop');
  assert.equal(r.spurs.length, 1);
  assert.ok(r.spurs[0].length >= 380 && r.spurs[0].length <= 500, `the walk down and back: ${r.spurs[0].length} m`);
  const [tx, ty] = xy(r.spurs[0].lat, r.spurs[0].lon);
  assert.ok(Math.hypot(tx - 200, ty + 200) < 30, `where it turned (${tx}, ${ty})`);
  near(r.route.length, 1600, 10, 'round the square, not down the dead end');
  courseXY(r).forEach(([x, y]) => assert.ok(y > -2, `(${x}, ${y})`));
});

test('a track that turns back at its start: the start goes', () => {
  // Down the dead end first, back up, then round the square.
  const t = track([[200, -150], [200, 0], [400, 0], [400, 400], [0, 400], [0, 0], [200, 0], [200, -200], [200, -150]]);
  const r = C.gpsCourse(SQUARE, t.lat, t.lon, ALL);
  assert.equal(r.ok, true);
  assert.equal(r.kind, 'loop');
  near(r.route.length, 1600, 10);
});

test('a waypoint snapped past a corner, down the road that goes on, is dropped: no spike', () => {
  // The square with a road going on east from its south-east corner; the track
  // cuts the corner wide, its middle nearer that road than the one going north.
  const g = roads([
    { pts: line([[0, 0], [200, 0], [400, 0], [400, 400], [0, 400], [0, 0]]) },
    { pts: line([[400, 0], [480, 0]]) },
  ]);
  const t = track([[30, 0], [400, -12], [470, 0], [400, 50], [400, 400], [0, 400], [0, 30]], 8, 2);
  const r = C.gpsCourse(g, t.lat, t.lon, ALL);
  assert.equal(r.ok, true);
  assert.equal(r.spurs.length, 0, 'not an out and back of the track itself');
  near(r.route.length, 1600, 10, 'round the corner, not out to the waypoint and back');
  courseXY(r).forEach(([x, y]) => assert.ok(x < 402, `(${x}, ${y})`));
});

test('a real hairpin is kept: its two ways part', () => {
  // North 300 m, round a bend of 20 m radius, south again 40 m to the east, and on.
  const bend = [];
  for (let a = 180; a >= 0; a -= 15) bend.push([Math.round(20 + 20 * Math.cos(a * Math.PI / 180)), Math.round(300 + 20 * Math.sin(a * Math.PI / 180))]);
  const pts = [[0, 0], ...bend, [40, -200]];
  const g = roads([{ pts: line(pts, 50), cls: 'tertiary' }]);
  const t = track(pts, 6, 3);
  const r = C.gpsCourse(g, t.lat, t.lon, ALL);
  assert.equal(r.ok, true);
  assert.equal(r.kind, 'stage');                        // ends 204 m apart, 5 % of 860 m is 43 m
  assert.equal(r.spurs.length, 0);
  const top = Math.max(...courseXY(r).map(([, y]) => y));
  assert.ok(top > 310, `the course goes round the bend (${top})`);
  near(r.route.length, r.trackLength, 30);
});

test('a stretch of track off the roads is found, the course goes by the road', () => {
  // Round the square, but across its north-west corner, 200 m from each side, over the fields.
  const t = track([[30, 0], [400, 0], [400, 400], [200, 400], [0, 200], [0, 0]], 8, 2);
  const r = C.gpsCourse(SQUARE, t.lat, t.lon, ALL);
  assert.equal(r.ok, true);
  near(r.route.length, 1600, 10, 'the corner by the road');
  assert.equal(r.off.length, 1);
  assert.ok(r.off[0].length >= 150 && r.off[0].length <= 220, `off for ${r.off[0].length} m`);   // 35 m from both roads and more
  near(r.offLength, r.off[0].length, 0);
  const mid = Math.floor(r.off[0].lat.length / 2), [ox, oy] = xy(r.off[0].lat[mid], r.off[0].lon[mid]);
  assert.ok(Math.hypot(ox - 100, oy - 300) < 30, `the stretch is the cut corner (${ox}, ${oy})`);
});

test('the kind can be forced; a track far from every road finds none', () => {
  const t = track([[30, 0], [400, 0], [400, 400], [0, 400], [0, 0]]);
  const r = C.gpsCourse(SQUARE, t.lat, t.lon, ALL, 'stage');
  assert.equal(r.kind, 'stage');
  assert.equal(r.ok, true);
  const far = { lat: t.lat.map((a) => a + 0.05), lon: t.lon };
  const none = C.gpsCourse(SQUARE, far.lat, far.lon, ALL);
  assert.equal(none.ok, false);
  assert.equal(none.why, 'no_road');
});

test('a dual carriageway: waypoints on either side do not make the course zigzag', () => {
  // Two one-way halves 12 m apart, joined every 200 m, and a loop back by the west.
  const east = line([[0, 0], [0, 1000]]), west = line([[-12, 0], [-12, 1000]]);
  const g = roads([
    { pts: east, cls: 'primary' }, { pts: west, cls: 'primary' },
    ...[0, 200, 400, 600, 800, 1000].map((y) => ({ pts: [[-12, y], [0, y]], cls: 'primary' })),
    { pts: line([[-12, 1000], [-300, 1000], [-300, 0], [-12, 0]]) },
  ]);
  // The track runs between the two halves (6 m from each).
  const t = track([[-6, 50], [-6, 1000], [-300, 1000], [-300, 0], [-6, 0], [-6, 30]], 8, 5, 11);
  const r = C.gpsCourse(g, t.lat, t.lon, ALL);
  assert.equal(r.ok, true);
  near(r.route.length, 2600, 40, 'once round, without going back and forth between the halves');
});

/* ------------------------------------------------------------- The roads of Angkor */

test('the sample loop of Angkor, recorded with a few metres of error, comes back as itself', () => {
  const g = graphOf(SMALL_FIXTURE), { route } = routeThrough(g, SAMPLES.loop.waypoints, 'loop', ALL);
  const L = route.line, pts = L.lat.map((a, i) => xy(a, L.lon[i]));
  const start = Math.floor(pts.length / 3);            // the recording starts anywhere on the loop
  const t = track(pts.slice(start).concat(pts.slice(1, start)), 10, 6, 3);
  const r = C.gpsCourse(g, t.lat, t.lon, ALL);
  assert.equal(r.ok, true);
  assert.equal(r.kind, 'loop');
  near(r.route.length, route.length, route.length * 0.02, 'the same length');
  assert.deepEqual(plain(r.off), []);
  const back = r.route.line;
  for (let i = 0; i < back.lat.length; i += 3) {
    assert.ok(C.nearestOnLine(back.lat[i], back.lon[i], L.lat, L.lon, true).dist < 15, 'the course is the sample loop');
  }
  for (let i = 0; i < L.lat.length; i += 3) {
    assert.ok(C.nearestOnLine(L.lat[i], L.lon[i], back.lat, back.lon, true).dist < 15, 'all of it');
  }
});

test('the sample stage of Angkor comes back as a stage, from its start to its finish', () => {
  const g = graphOf(SMALL_FIXTURE), { route } = routeThrough(g, SAMPLES.stage.waypoints, 'stage', ALL);
  const L = route.line, pts = L.lat.map((a, i) => xy(a, L.lon[i]));
  const t = track(pts, 10, 6, 5);
  const r = C.gpsCourse(g, t.lat, t.lon, ALL);
  assert.equal(r.ok, true);
  assert.equal(r.kind, 'stage');
  near(r.route.length, route.length, route.length * 0.02);
  const n = L.lat.length - 1, w = r.waypoints;
  assert.ok(C.distance(w[0].lat, w[0].lon, L.lat[0], L.lon[0]) < 20, 'the start');
  assert.ok(C.distance(w[w.length - 1].lat, w[w.length - 1].lon, L.lat[n], L.lon[n]) < 20, 'the finish');
});

/* ------------------------------------------------------------------ Reading the file */

const LINE = [[104.18, 10.6], [104.181, 10.6], [104.182, 10.601], [104.183, 10.601]];

test('GeoJSON: the lines of a collection, one after the other; its points left', () => {
  const fc = {
    type: 'FeatureCollection',
    features: [
      { type: 'Feature', properties: { name: 'Boucle du marché' }, geometry: { type: 'LineString', coordinates: LINE.slice(0, 2) } },
      { type: 'Feature', properties: { n: 18 }, geometry: { type: 'Point', coordinates: [104.1805, 10.6001] } },
      { type: 'Feature', properties: {}, geometry: { type: 'MultiLineString', coordinates: [LINE.slice(2, 3), [LINE[3].concat([12.5])]] } },
    ],
  };
  const r = C.readGpsTrack('﻿' + JSON.stringify(fc));
  assert.equal(r.ok, true);
  assert.equal(r.format, 'geojson');
  assert.equal(r.name, 'Boucle du marché');
  assert.deepEqual(plain(r.lat), LINE.map((p) => p[1]));
  assert.deepEqual(plain(r.lon), LINE.map((p) => p[0]));
  assert.equal(r.dropped, 0);
  near(r.length, 109.4 + 155.2 + 109.4, 2);
  // A bare geometry, a single feature; repeated fixes kept once.
  const bare = C.readGpsTrack(JSON.stringify({ type: 'LineString', coordinates: [LINE[0], LINE[0], LINE[1], LINE[2]] }));
  assert.equal(bare.ok, true);
  assert.equal(bare.lat.length, 3);
  assert.equal(C.readGpsTrack(JSON.stringify({ type: 'Feature', geometry: { type: 'LineString', coordinates: LINE } })).lat.length, 4);
});

test('GPX: the track points, any order of attributes, its name; route points when there is no track', () => {
  const gpx = `<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">
  <metadata><name>Not this one</name></metadata>
  <trk><name>Kep &amp; the crabs</name><trkseg>
    <trkpt lat="10.6" lon="104.18"><ele>3</ele><time>2026-12-15T06:00:00Z</time></trkpt>
    <trkpt lon='104.181' lat='10.6'/>
  </trkseg><trkseg>
    <trkpt lat="10.601" lon="104.182"></trkpt>
    <trkpt lat="x" lon="104.1825"></trkpt>
    <trkpt lat="10.601" lon="104.183"></trkpt>
  </trkseg></trk>
</gpx>`;
  const r = C.readGpsTrack(gpx);
  assert.equal(r.ok, true);
  assert.equal(r.format, 'gpx');
  assert.equal(r.name, 'Kep & the crabs');
  assert.deepEqual(plain(r.lat), LINE.map((p) => p[1]));
  assert.equal(r.dropped, 1);
  const rte = C.readGpsTrack('<gpx><metadata><name>Une route</name></metadata><rte>' +
    LINE.map(([x, y]) => `<rtept lat="${y}" lon="${x}"/>`).join('') + '</rte></gpx>');
  assert.equal(rte.ok, true);
  assert.equal(rte.name, 'Une route');
  assert.equal(rte.lon.length, 4);
});

test('what is not a track says why', () => {
  const why = (text) => C.readGpsTrack(text).why;
  assert.equal(why(''), 'not_track');
  assert.equal(why('{ not json'), 'not_track');
  assert.equal(why('[1, 2]'), 'not_track');
  assert.equal(why('<html><body>no</body></html>'), 'not_track');
  assert.equal(why(JSON.stringify({ type: 'FeatureCollection', features: [{ type: 'Feature', geometry: { type: 'Point', coordinates: [104, 10] } }] })), 'no_line');
  assert.equal(why('<gpx><wpt lat="10" lon="104"/></gpx>'), 'no_line');
  assert.equal(why(JSON.stringify({ type: 'LineString', coordinates: [[104.18, 10.6], [104.1805, 10.6]] })), 'too_short');
  assert.equal(why(JSON.stringify({ type: 'LineString', coordinates: [[0, 0], [200, 95], [104.18, 'a']] })), 'no_line');
  const many = { type: 'LineString', coordinates: Array.from({ length: C.GPS.maxPoints + 1 }, (_, i) => [104 + i * 1e-5, 10]) };
  assert.equal(why(JSON.stringify(many)), 'too_many');
});
