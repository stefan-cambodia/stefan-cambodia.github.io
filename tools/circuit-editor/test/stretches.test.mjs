// Kinds of place along the course (FORMAT.md, « Tronçons »): the author's marks on
// the Kep loop become the file's `stretches`, each from its point to the next mark's,
// a loop's last one round past the start; marks of no kind or far from the course
// are left out; the stretches never change the hash, and a circuit without marks is
// the file it always was. A file made elsewhere is read back as marks.
import test from 'node:test';
import assert from 'node:assert/strict';
import { loadCore, readSchema, validateSchema, plain, graphOf, routeThrough } from './helpers.mjs';

const C = loadCore();
const schema = readSchema();
const g = graphOf('kep-roundabouts.overpass.json.gz');
const WAYPOINTS = [[10.4891352, 104.2891142], [10.479732693371972, 104.29179755505713], [10.48935071938806, 104.28939630239996]];
const { wps, route } = routeThrough(g, WAYPOINTS, 'loop', C.DEFAULT_ALLOWED, 200);
const base = {
  id: 'kep-stretches', name: 'Kep stretches', author: 'test', kind: 'loop', laps: 3, scale: 1, vertical_scale: 1, road_width: 11,
  spacing: 4, allowed_classes: C.DEFAULT_ALLOWED, waypoints: wps.map((w) => [w.lat, w.lon]), relief: false,
};
const build = (more) => C.buildTrack(g, route.line, { ...base, ...more }, null, null);
const plainBuild = build({});
const ll = C.trackToLatLon(plainBuild.track);
const n = plainBuild.track.points.length;
const at = (k, kind) => [ll[k][0], ll[k][1], kind];

test('without marks the file is what it was', () => {
  assert.ok(plainBuild.ok, JSON.stringify(plainBuild.errors));
  assert.equal(plainBuild.track.stretches, undefined);
  assert.equal(plainBuild.track.editor.stretch_marks, undefined);
  assert.deepEqual(plain(plainBuild.stretches), []);
});

test('the marks become stretches, the last round past the start, the hash unchanged', () => {
  const k = [Math.floor(n * 0.1), Math.floor(n * 0.4), Math.floor(n * 0.7)];
  // Given out of order: the file has them along the course.
  const marks = [at(k[1], 'bungalows'), at(k[0], 'market'), at(k[2], 'seafront')];
  const r = build({ stretch_marks: marks });
  assert.ok(r.ok);
  const t = r.track;
  assert.deepEqual(validateSchema(schema, t), []);
  assert.deepEqual(plain(C.checkTrack(t).errors), []);
  assert.equal(t.hash, plainBuild.track.hash, 'the stretches are outside the hash');
  assert.deepEqual(plain(t.stretches), { v: 1, items: [[k[0], k[1], 'market'], [k[1], k[2], 'bungalows'], [k[2], k[0], 'seafront']] });
  assert.deepEqual(plain(t.editor.stretch_marks), plain(marks));
  // Read back: the same marks, so « Ouvrir » finds them; from the stretches alone, marks that give them again.
  assert.deepEqual(plain(C.cleanStretchMarks(JSON.parse(JSON.stringify(t)).editor.stretch_marks)), plain(marks));
  const again = build({ stretch_marks: C.marksOfStretches(t.stretches, C.trackToLatLon(t)) });
  assert.deepEqual(plain(again.track.stretches), plain(t.stretches));
});

test('a mark of no kind ends a stretch; one alone on a loop covers it all', () => {
  const k0 = Math.floor(n * 0.2), k1 = Math.floor(n * 0.5);
  let t = build({ stretch_marks: [at(k0, 'hill'), at(k1, '')] }).track;
  assert.deepEqual(plain(t.stretches.items), [[k0, k1, 'hill']]);
  const back = C.marksOfStretches(t.stretches, ll);
  assert.deepEqual(plain(back.map((m) => m[2])), ['hill', '']);
  t = build({ stretch_marks: [at(k0, 'beach')] }).track;
  assert.deepEqual(plain(t.stretches.items), [[k0, k0 - 1, 'beach']]);
  // On the same point the later mark wins.
  t = build({ stretch_marks: [at(k0, 'hill'), at(k1, 'market'), at(k0, 'boulevard')] }).track;
  assert.deepEqual(plain(t.stretches.items), [[k0, k1, 'boulevard'], [k1, k0, 'market']]);
});

test('on a stage a stretch never runs past the finish', () => {
  const r = build({ kind: 'stage', stretch_marks: [at(Math.floor(n * 0.3), 'market'), at(Math.floor(n * 0.6), 'beach')] });
  assert.ok(r.ok);
  const m = r.track.points.length, items = r.track.stretches.items;
  assert.equal(items.length, 2);
  assert.equal(items[1][1], m - 1);
  items.forEach((it) => assert.ok(it[1] > it[0]));
});

test('bad marks are left out, a far one with a note', () => {
  const marks = C.cleanStretchMarks([[10.48, 104.29, 'lunar'], [100, 104.29, 'beach'], [10.48, 'x', 'beach'], 'beach', [10.48, 104.29, 'beach', 1]]);
  assert.deepEqual(plain(marks), [[10.48, 104.29, 'beach']]);
  assert.equal(C.cleanStretchMarks(new Array(500).fill([10.48, 104.29, 'hill'])).length, C.LIMITS.maxStretches);
  const r = build({ stretch_marks: [[10.6, 104.4, 'market']] });
  assert.ok(r.ok);
  assert.equal(r.track.stretches, undefined);
  assert.ok(r.notes.some((x) => x.code === 'stretch_far'));
});

test('the draft keeps the marks', () => {
  const marks = [at(5, 'market'), at(40, '')];
  const d = C.makeDraft('loop', base.waypoints, {}, null, null, '2026-12-16T20:00:00Z', [], [], [], '', { gates: [], jumps: [], stretches: marks });
  assert.deepEqual(plain(d.stretch_marks), plain(marks));
  const back = C.parseDraft(JSON.stringify(d));
  assert.deepEqual(plain(back.stretch_marks), plain(marks));
});
