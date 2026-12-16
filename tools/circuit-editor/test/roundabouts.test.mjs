// Roundabouts laid as rings (FORMAT.md, « Ronds-points »): on the Kep loop, whose
// course takes two OpenStreetMap roundabouts, the editor writes both in the file,
// bends the course round each island the way the traffic goes, sizes an island for
// the monument that stands on it, and a circuit made without them is the file it
// always was.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  loadCore, readSchema, validateSchema, formatRuleErrors, plain, graphOf, routeThrough, referenceHash, canonicalText,
} from './helpers.mjs';

const C = loadCore();
const schema = readSchema();
const g = graphOf('kep-roundabouts.overpass.json.gz');
// The waypoints of tkep-mini, as published on 15 Dec. 2026.
const WAYPOINTS = [[10.4891352, 104.2891142], [10.479732693371972, 104.29179755505713], [10.48935071938806, 104.28939630239996]];
const { wps, route } = routeThrough(g, WAYPOINTS, 'loop', C.DEFAULT_ALLOWED, 200);
const base = {
  id: 'kep-rings', name: 'Kep rings', author: 'test', kind: 'loop', laps: 3, scale: 1, vertical_scale: 1, road_width: 11,
  spacing: 4, allowed_classes: C.DEFAULT_ALLOWED, waypoints: wps.map((w) => [w.lat, w.lon]), relief: false,
};
const build = (more, lib = null) => C.buildTrack(g, route.line, { ...base, ...more }, null, lib);

function assertValid(t) {
  assert.deepEqual(validateSchema(schema, t), []);
  assert.deepEqual(formatRuleErrors(t).errors, []);
  assert.deepEqual(plain(C.checkTrack(t).errors), []);
  assert.equal(t.hash, referenceHash(t), 'the hash worked out apart agrees');
}

const ringed = build({});
const flat = build({ roundabouts: false });

test('the Kep loop takes two roundabouts, and its file has both', () => {
  assert.ok(route.ok);
  assert.ok(ringed.ok, JSON.stringify(ringed.errors));
  const t = ringed.track;
  assertValid(t);
  assert.equal(t.roundabouts.length, 2);
  assert.equal(ringed.stats.roundabouts, 2);
  t.roundabouts.forEach((r) => {
    assert.equal(r.length, 4);
    assert.ok(r[2] >= C.ISLAND_MIN && r[2] <= C.ISLAND_MAX, 'island ' + r[2]);
    assert.equal(r[3], 11, 'the ring is as wide as the road');
  });
  assert.match(canonicalText(t), /\nroundabouts=\d+,-?\d+,\d+,\d+;\d+,-?\d+,\d+,\d+\n$/);
});

test('the course goes round each island, never over it, and the way the traffic does', () => {
  const t = ringed.track, p = t.points, n = p.length;
  t.roundabouts.forEach(([cx, cz, r, w]) => {
    const mid = r + w / 2;
    let near = 0, turn = 0, last = null;
    for (let i = 0; i < n; i++) {
      const d = Math.hypot(p[i][0] - cx, p[i][2] - cz);
      assert.ok(d >= r + w / 2 - 0.05, `point ${i} is ${d.toFixed(2)} m from the centre, on the island's side of the ring`);
      if (d > r + w) { last = null; continue; }
      near++;
      // Seen from above, anticlockwise: x east, z south, so the angle is atan2(-dz, dx).
      const a = Math.atan2(-(p[i][2] - cz), p[i][0] - cx);
      if (last !== null) {
        let da = a - last;
        while (da > Math.PI) da -= 2 * Math.PI;
        while (da < -Math.PI) da += 2 * Math.PI;
        turn += da;
      }
      last = a;
    }
    assert.ok(near >= 3, 'the course passes on the ring');
    assert.ok(turn > 0.3, `the course turns anticlockwise round the island (${turn.toFixed(2)} rad)`);
    assert.ok(mid > r);
  });
});

test('without roundabouts the file has no field and its hash no line', () => {
  assert.ok(flat.ok);
  assertValid(flat.track);
  assert.equal(flat.track.roundabouts, undefined);
  assert.equal(flat.stats.roundabouts || 0, 0);
  assert.doesNotMatch(canonicalText(flat.track), /roundabouts=/);
  assert.notEqual(flat.track.hash, ringed.track.hash);
  // Off is written in the editor's settings, and only then.
  assert.equal(flat.track.editor.roundabouts, false);
  assert.equal(ringed.track.editor.roundabouts, undefined);
});

test('the Angkor roads have no roundabout: their sample files (fixtures.test) stay as they were', () => {
  const other = graphOf('angkor-wat.overpass.json');
  assert.equal(other.ways.some((w) => w.ring), false);
});

test('a monument on the island: the island is sized for it, the editor puts it in the middle', () => {
  const [cx, cz, r0] = ringed.track.roundabouts[1];
  const t = ringed.track, enu = C.makeEnu(t.origin.lat, t.origin.lon);
  // The island's centre on the Earth, then a monument 3 m from it, as a photo would place it.
  const ll = enu.inverse(cx * t.scale + 3, -cz * t.scale);
  const big = { id: 'statue', family: 'monument', w: 16, d: 16, cx: 0, cz: 0 };
  const lib = new Map([['statue', big]]);
  const res = build({ objects: [{ kind: 'statue', lat: ll[0], lon: ll[1], heading: 0, size: 1 }] }, lib);
  assert.ok(res.ok, JSON.stringify(res.errors));
  assertValid(res.track);
  const r = res.track.roundabouts.find((x) => Math.hypot(x[0] - cx, x[1] - cz) < 1);
  assert.ok(r, 'the ring is still there');
  // Half the diagonal of 16 m by 16 m, plus a metre of lawn.
  assert.ok(r[2] >= 8 * Math.SQRT2 + 1 - 0.01, `island ${r[2]} for a monument of 16 m`);
  assert.ok(r[2] > r0);
  // The place the editor gives the monument: the middle of the island.
  const spot = C.clearOfRoad(res.track, { kind: 'statue', lat: ll[0], lon: ll[1], heading: 0, size: 1 }, big, null);
  assert.ok(spot && spot.ring, 'the monument goes to the ring\'s centre');
  const q = enu.forward(spot.lat, spot.lon);
  assert.ok(Math.hypot(q[0] / t.scale - r[0], -q[1] / t.scale - r[1]) < 0.05);
});

test('a bad roundabout in a file is refused by name', () => {
  const t = plain(ringed.track);
  t.roundabouts[0][2] = 0.5;
  t.hash = referenceHash(t);
  const errs = plain(C.checkTrack(t).errors);
  assert.ok(errs.some((e) => JSON.stringify(e).includes('roundabouts')), JSON.stringify(errs));
});
