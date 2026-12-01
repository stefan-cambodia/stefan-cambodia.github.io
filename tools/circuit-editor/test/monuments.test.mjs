// Monuments (core, « Monuments » in FORMAT.md): the known ones are placed by
// themselves among the objects of a course passing near them.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { loadCore, plain, TOOL_DIR } from './helpers.mjs';

const C = loadCore();
const S = { lat: 10.599058, lon: 104.1838276 };        // the equestrian statue on the Kampot riverside
const m = C.metersPerDegree(S.lat);
const at = (east, north) => ({ lat: S.lat + north / m.lat, lon: S.lon + east / m.lon });
// A straight road running east-west, `off` metres north of the statue.
function road(off) {
  const a = at(-300, off), b = at(300, off), lat = [], lon = [];
  for (let i = 0; i <= 30; i++) { lat.push(a.lat + (b.lat - a.lat) * i / 30); lon.push(a.lon + (b.lon - a.lon) * i / 30); }
  return { lat, lon, closed: false };
}
const STATUE = { id: 'kampot-equestrian-statue', kind: 'kampot_equestrian_statue', lat: S.lat, lon: S.lon, heading: 29, size: 1 };

test('landmarks.js beside the page is a list the editor can read', () => {
  const ctx = vm.createContext({ window: {} });
  vm.runInContext(fs.readFileSync(new URL('landmarks.js', TOOL_DIR), 'utf8'), ctx);
  const L = ctx.window.CIRCUIT_LANDMARKS;
  assert.equal(L.v, 1);
  assert.ok(L.items.length >= 1);
  const ids = new Set();
  L.items.forEach((e) => {
    const k = C.cleanLandmark(e);
    assert.ok(k, JSON.stringify(e));
    assert.notEqual(k.kind, C.MONUMENT_PENDING);
    assert.ok(!ids.has(k.id), 'ids are unique');
    ids.add(k.id);
  });
  // The statue of the lot of 1 December 2026 is there.
  assert.ok(ids.has('kampot-equestrian-statue'));
});

test('a course within reach gets the monument, once, where it stands', () => {
  const known = C.knownMonuments([STATUE], []);
  const r = C.monumentsToPlace([], road(13), known, [], null);
  assert.equal(r.add.length, 1);
  assert.deepEqual(plain(r.add[0]), { kind: 'kampot_equestrian_statue', lat: S.lat, lon: S.lon, heading: 29, size: 1 });
  assert.equal(r.near.length, 1);
  // Already there (or moved a little by the author): nothing more.
  const moved = Object.assign({}, r.add[0], { lat: at(3, 2).lat, lon: at(3, 2).lon });
  assert.equal(C.monumentsToPlace([moved], road(13), known, [], null).add.length, 0);
  // Too far: nothing, and not near.
  const far = C.monumentsToPlace([], road(C.MONUMENT_REACH_M + 20), known, [], null);
  assert.equal(far.add.length + far.near.length, 0);
});

test('a monument the author took off stays off', () => {
  const known = C.knownMonuments([STATUE], []);
  const r = C.monumentsToPlace([], road(13), known, ['kampot-equestrian-statue'], null);
  assert.equal(r.add.length, 0);
  assert.equal(r.near.length, 1);
  assert.deepEqual(plain(C.cleanMonumentIds(['kampot-equestrian-statue', 'kampot-equestrian-statue', 'Bad Id', 3, 'photo:0123abcd'])),
    ['kampot-equestrian-statue', 'photo:0123abcd']);
});

test('a monument marked on a photo stands as a stand-in facing the road, until it is modelled', () => {
  const photo = at(6, 12);
  const mark = { id: 'photo:0123456789abcdef', kind: 'anything', lat: photo.lat, lon: photo.lon, heading: null, photo: 'x.heic' };
  let known = C.knownMonuments([], [mark]);
  assert.equal(known[0].kind, C.MONUMENT_PENDING);
  const r = C.monumentsToPlace([], road(13), known, [], () => 0);
  assert.equal(r.add.length, 1);
  assert.equal(r.add[0].kind, C.MONUMENT_PENDING);
  assert.equal(r.add[0].heading, 0);
  // The author moves the stand-in 25 m: it is still the one, nothing is added.
  const standIn = Object.assign({}, r.add[0], at(-15, -8));
  assert.equal(C.monumentsToPlace([standIn], road(13), known, [], () => 0).add.length, 0);
  // Modelled since: the stand-in is swapped for the model, at the model's place.
  known = C.knownMonuments([STATUE], [mark]);
  assert.equal(known.length, 1, 'the mark near a modelled monument is that monument');
  const s = C.monumentsToPlace([{ kind: 'palm_a', lat: S.lat, lon: S.lon, heading: 0, size: 1 }, standIn], road(13), known, [], null);
  assert.equal(s.add.length, 0);
  assert.equal(s.swap.length, 1);
  assert.equal(s.swap[0][0], 1);
  assert.equal(s.swap[0][1].kind, 'kampot_equestrian_statue');
  assert.equal(C.monumentOf(standIn, known).id, 'kampot-equestrian-statue');
  assert.equal(C.monumentOf({ kind: 'palm_a', lat: S.lat, lon: S.lon }, known), null);
});

test('a photo can say it shows a monument; it takes none of the place\'s views', () => {
  const p = (view) => ({ lat: S.lat, lon: S.lon, view });
  const v = plain(C.photoViews([p(null), p('monument'), p(null)]).map((x) => x.view));
  assert.deepEqual(v, ['front', 'monument', 'left']);
  assert.equal(C.cleanPhoto({ lat: 1, lon: 1, view: 'monument' }, false).view, 'monument');
  assert.equal(C.cleanPhoto({ lat: 1, lon: 1, view: 'statue' }, false).view, null);
});
