// Gates and ramps placed by hand (FORMAT.md, « Checkpoints, portes et tremplins »):
// each spot lands on the nearest point of the course, the file says so, its hash
// takes a `jumps` line only when the field is there, and a circuit made without
// these choices is the file it always was.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {
  loadCore, readSchema, validateSchema, formatRuleErrors, plain, graphOf, routeThrough, referenceHash, canonicalText,
  SMALL_FIXTURE, SAMPLES, FIXTURES,
} from './helpers.mjs';

const C = loadCore();
const schema = readSchema();
const g = graphOf(SMALL_FIXTURE);
const sample = SAMPLES.loop;
const { wps, route } = routeThrough(g, sample.waypoints, 'loop', C.DEFAULT_ALLOWED);
const base = { ...sample.settings, allowed_classes: C.DEFAULT_ALLOWED, waypoints: wps.map((w) => [w.lat, w.lon]) };
const build = (more) => C.buildTrack(g, route.line, { ...base, ...more }, null);

function assertValid(t) {
  assert.deepEqual(validateSchema(schema, t), []);
  assert.deepEqual(formatRuleErrors(t).errors, []);
  assert.deepEqual(plain(C.checkTrack(t).errors), []);
  assert.equal(t.hash, referenceHash(t), 'the hash worked out apart agrees');
}

// Points of the plain build on a straight, well away from the ends.
const plainBuild = build({});
const ll = C.trackToLatLon(plainBuild.track);
const n = plainBuild.track.points.length;
const spot = (i) => [ll[i][0], ll[i][1]];

test('without the new choices the file is the one written before', () => {
  assert.ok(plainBuild.ok);
  const before = JSON.parse(fs.readFileSync(new URL(sample.file, FIXTURES), 'utf8'));
  assert.equal(plainBuild.track.hash, before.hash, 'the committed sample keeps its hash');
  assert.equal(plainBuild.track.jumps, undefined, 'no jumps field: the game lays its ramps');
  assert.ok(!canonicalText(plainBuild.track).includes('jumps='));
  assert.equal(plainBuild.track.editor.jumps_mode, undefined);
  assert.equal(plainBuild.track.editor.gates_mode, undefined);
});

test('ramps by hand stand on the nearest points, in course order', () => {
  const want = [Math.round(n * 0.62), Math.round(n * 0.3)];
  const r = build({ jumps_mode: 'hand', jump_spots: want.map(spot) });
  assert.ok(r.ok, JSON.stringify(r.errors));
  assertValid(r.track);
  assert.deepEqual(plain(r.track.jumps), want.slice().sort((a, b) => a - b));
  assert.ok(canonicalText(r.track).endsWith(`jumps=${r.track.jumps.join(',')}\n`));
  assert.notEqual(r.track.hash, plainBuild.track.hash);
  assert.equal(r.stats.jumps, 2);
  assert.deepEqual(plain(r.track.editor.jump_spots), want.map(spot));
  // The same spots read back from the file give the same file.
  const again = build({ jumps_mode: 'hand', jump_spots: r.track.editor.jump_spots });
  assert.equal(again.track.hash, r.track.hash);
});

test('no ramps at all is a file with an empty list, not one without', () => {
  const r = build({ jumps_mode: 'none' });
  assertValid(r.track);
  assert.deepEqual(plain(r.track.jumps), []);
  assert.ok(canonicalText(r.track).endsWith('jumps=\n'));
  assert.notEqual(r.track.hash, plainBuild.track.hash);
});

test('a spot far from the course, by the start or on top of another is left out and said', () => {
  const far = [ll[Math.round(n / 2)][0] + 0.01, ll[Math.round(n / 2)][1]];
  const r = build({ jumps_mode: 'hand', jump_spots: [far, spot(1), spot(Math.round(n * 0.4)), spot(Math.round(n * 0.4) + 1)] });
  assertValid(r.track);
  assert.deepEqual(plain(r.track.jumps), [Math.round(n * 0.4)]);
  const codes = r.notes.map((x) => x.code);
  assert.ok(codes.includes('jump_far'), codes.join());
  assert.ok(codes.includes('jump_end'), codes.join());
  assert.ok(codes.includes('jump_close'), codes.join());
});

test('gates by hand replace the automatic ones; none is an empty list', () => {
  const want = [Math.round(n * 0.2), Math.round(n * 0.5), Math.round(n * 0.8)];
  const r = build({ gates_mode: 'hand', gate_spots: want.map(spot) });
  assertValid(r.track);
  assert.deepEqual(plain(r.track.gates), want);
  assert.equal(r.track.editor.gates_mode, 'hand');
  assert.equal(r.track.editor.gates_auto, false);
  const none = build({ gates_mode: 'none' });
  assert.deepEqual(plain(none.track.gates), []);
  // An older draft saying only gates_auto: false still means no gates.
  assert.equal(C.normalizeSettings({ gates_auto: false }).gates_mode, 'none');
  assert.equal(C.normalizeSettings({}).gates_mode, 'auto');
});

test('the checks refuse ramps out of order or out of the course', () => {
  const r = build({ jumps_mode: 'hand', jump_spots: [spot(Math.round(n * 0.3)), spot(Math.round(n * 0.6))] });
  for (const bad of [[r.track.jumps[1], r.track.jumps[0]], [0], [n + 5]]) {
    const t = { ...r.track, jumps: bad };
    t.hash = referenceHash(t);
    assert.ok(plain(C.checkTrack(t).errors).some((e) => e.code === 'jumps'), JSON.stringify(bad));
  }
});
