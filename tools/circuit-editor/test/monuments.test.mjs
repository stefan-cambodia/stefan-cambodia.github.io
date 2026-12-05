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

test('the owner\'s library: an item as the editor uses it, what it refuses', () => {
  const it = { v: 1, id: '0b97821e42cc5ac4', kind: 'photo', file: 'geomedia/photos/2026-12-01/20261201_093838.heic', name: '20261201_093838.heic',
    lat: 10.5991654, lon: 104.1838874, taken: '2026-12-01T09:38:38', publish: false, future_field: 1,
    monument: { landmark: 'kampot-equestrian-statue', lat: 10.599058, lon: 104.1838276, heading: 29 } };
  const c = plain(C.cleanMediaItem(it));
  assert.equal(c.file, it.file);
  assert.equal(c.publish, false);
  assert.deepEqual(c.monument, { landmark: 'kampot-equestrian-statue', lat: 10.599058, lon: 104.1838276, heading: 29 });
  assert.equal(C.cleanMediaItem(Object.assign({}, it, { id: 'XYZ' })), null);
  assert.equal(C.cleanMediaItem(Object.assign({}, it, { v: 2 })), null);
  assert.equal(C.cleanMediaItem(Object.assign({}, it, { file: '../secret.jpg' })), null, 'a photo outside the library is no item');
  // A video is never publiable; its track is kept as [lat, lon].
  const v = plain(C.cleanMediaItem({ v: 1, id: '1c6b3784cb486ca6', kind: 'video', name: 'r', publish: true, lat: 10.6, lon: 104.18,
    track: [[0, 10.6, 104.18], [2, 10.6001, 104.1801], ['x']] }));
  assert.equal(v.publish, false);
  assert.deepEqual(v.track, [[10.6, 104.18], [10.6001, 104.1801]]);
});

test('the public catalogue gets only the photos ticked « publiable », with the same hash', () => {
  const t = { id: 'x', hash: 'h', photos: [{ name: 'a', publish: true, image: 'data:' }, { name: 'b', image: 'data:' }, { name: 'c', media: '0123456789abcdef' }] };
  const p = C.publicTrack(t);
  assert.deepEqual(plain(p.photos.map((q) => q.name)), ['a']);
  assert.equal(p.hash, 'h');
  assert.equal(t.photos.length, 3, 'the track itself is left as it was');
  assert.equal('photos' in C.publicTrack({ id: 'x', photos: [{ name: 'b' }] }), false);
  const ph = plain(C.cleanPhoto({ lat: 1, lon: 1, media: '0123456789abcdef', publish: true }, false));
  assert.equal(ph.media, '0123456789abcdef');
  assert.equal(ph.publish, true);
  assert.deepEqual(plain(C.cleanPhoto({ lat: 1, lon: 1, media: 'nope', publish: 'yes' }, false)).media, undefined);
});

test('the monument a photo shows: its item\'s landmark, else the nearest to a photo marked « Monument », a modelled one first', () => {
  const pending = { id: 'photo:0123456789abcdef', kind: 'anything', lat: at(5, 12).lat, lon: at(5, 12).lon, heading: null };
  const known = C.knownMonuments([STATUE], [pending, { id: 'photo:fedcba9876543210', kind: 'x', lat: at(0, 400).lat, lon: at(0, 400).lon }]);
  const photo = Object.assign({ view: 'monument' }, at(6, 13));
  assert.equal(C.photoMonument(photo, null, known).id, 'kampot-equestrian-statue');
  assert.equal(C.photoMonument(Object.assign({}, photo, { view: 'front' }), null, known), null, 'a photo not marked shows none');
  assert.equal(C.photoMonument(photo, { landmark: 'kampot-equestrian-statue' }, known).id, 'kampot-equestrian-statue');
  const far = Object.assign({ view: 'monument' }, at(0, 395));
  assert.equal(C.photoMonument(far, null, known).id, 'photo:fedcba9876543210', 'only a stand-in near: that one');
  assert.equal(C.photoMonument(Object.assign({ view: 'monument' }, at(0, 1200)), null, known), null);
});

test('a request to improve an object: what is kept, what is refused', () => {
  const r = { v: 1, id: 'r20261201081500-ab12', object: 'kampot_equestrian_statue', text: 'Le cheval est trop court.', status: 'open',
    photos: [{ name: 'a.heic', media: '0b97821e42cc5ac4', lat: 10.6, lon: 104.18 }, { name: 'b.jpg', image: 'data:image/jpeg;base64,AAAA' }, 7],
    at: { lat: 10.6, lon: 104.18 }, created: '2026-12-01T08:15:00Z', by: 'circuit-editor', future: 1 };
  const c = plain(C.cleanRequest(r));
  assert.equal(c.kind, 'improve');
  assert.deepEqual(c.photos.map((p) => [p.name, p.media, !!p.image]), [['a.heic', '0b97821e42cc5ac4', false], ['b.jpg', null, true]]);
  assert.equal(c.done, null);
  assert.deepEqual(plain(C.cleanRequest(c)), c, 'a request read back is the same');
  assert.equal(C.cleanRequest(Object.assign({}, r, { id: 'r1' })), null);
  assert.equal(C.cleanRequest(Object.assign({}, r, { object: 'Bad Kind' })), null);
  assert.equal(C.cleanRequest(Object.assign({}, r, { text: '', photos: [] })), null, 'nothing said, nothing shown: no request');
  const done = plain(C.cleanRequest(Object.assign({}, r, { status: 'done', done: { date: '2026-12-02', note: 'cheval allongé (3D Buggy 1a2b3c4)' } })));
  assert.deepEqual(done.done, { date: '2026-12-02', note: 'cheval allongé (3D Buggy 1a2b3c4)' });
  const many = plain(C.cleanRequest(Object.assign({}, r, { photos: Array.from({ length: 9 }, (_, i) => ({ name: 'p' + i })) })));
  assert.equal(many.photos.length, C.REQUEST_MAX_PHOTOS);
});

test('the library marks the objects modelled from a photo', () => {
  const ctx = vm.createContext({ window: {} });
  vm.runInContext(fs.readFileSync(new URL('objects-library.js', TOOL_DIR), 'utf8'), ctx);
  const ph = ctx.window.CIRCUIT_OBJECTS.objects.filter((e) => e.ph);
  assert.ok(ph.length >= 1);
  ph.forEach((e) => assert.ok(typeof e.ph.photo === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(e.ph.date), e.id));
  assert.ok(ph.some((e) => e.id === 'kampot_equestrian_statue' && e.ph.media === '0b97821e42cc5ac4'));
});

// A monument against the carriageway: the game's world is smaller than the real
// one and its roads wider, so a monument a few real metres from the road lands
// on the road of the game. A course of the game, hand-made: game metres, x east,
// z south, the road 11 m wide.
const ORIGIN = { lat: 10.6, lon: 104.18 };
const course = (xz, width = 11, kind = 'stage') => ({ kind, scale: 2.5, origin: ORIGIN, points: xz.map(([x, z]) => [x, 0, z, width, 0, 0]) });
const STRAIGHT = course(Array.from({ length: 41 }, (_, i) => [i * 10, 0]));           // 400 m to the east
const enu = C.makeEnu(ORIGIN.lat, ORIGIN.lon);
// An object at (x, z) game metres of that course; a 6 m square footprint.
const SQUARE = { w: 6, d: 6, cx: 0, cz: 0 };
const standing = (x, z, more = {}) => { const ll = enu.inverse(x * 2.5, -z * 2.5); return { kind: 'globe', lat: ll[0], lon: ll[1], heading: 0, size: 1, ...more }; };
const gameXZ = (p) => { const e = enu.forward(p.lat, p.lon); return [e[0] / 2.5, -e[1] / 2.5]; };
const close = (a, b, tol, msg) => assert.ok(Math.abs(a - b) <= tol, `${msg ?? ''} ${a} is not within ${tol} of ${b}`);

test('the room the carriageway leaves an object', () => {
  close(C.roadRoom(STRAIGHT, standing(200, 20), SQUARE), 20 - 3 - 5.5, 0.01, 'beside the road');
  close(C.roadRoom(STRAIGHT, standing(200, 4), SQUARE), 4 - 3 - 5.5, 0.01, 'on the road');
  close(C.roadRoom(STRAIGHT, standing(200, -4), SQUARE), 4 - 3 - 5.5, 0.01, 'on the road, the other side');
  close(C.roadRoom(course([[0, 0], [400, 0]], 6), standing(200, 8), SQUARE), 8 - 3 - 3, 0.01, 'a narrow road leaves more');
  // Twice as big, turned a quarter of a turn, stretched: its footprint follows.
  close(C.roadRoom(STRAIGHT, standing(200, 20, { size: 2 }), SQUARE), 20 - 6 - 5.5, 0.01, 'twice the size');
  close(C.roadRoom(STRAIGHT, standing(200, 20), { w: 2, d: 10, cx: 0, cz: 0 }), 20 - 5 - 5.5, 0.01, 'its depth across the road');
  close(C.roadRoom(STRAIGHT, standing(200, 20, { heading: 90 }), { w: 2, d: 10, cx: 0, cz: 0 }), 20 - 1 - 5.5, 0.01, 'turned along the road');
  assert.equal(C.roadRoom(null, standing(0, 0), SQUARE), Infinity);
});

test('a monument with room beside the road stays where it stands', () => {
  const o = standing(200, 20);
  const r = plain(C.clearOfRoad(STRAIGHT, o, SQUARE, null));
  assert.deepEqual([r.lat, r.lon, r.heading, r.moved, r.clear], [o.lat, o.lon, 0, 0, true]);
  // Just enough: MONUMENT_VERGE_M between its footprint and the edge of the road.
  assert.equal(C.clearOfRoad(STRAIGHT, standing(200, 5.5 + 3 + C.MONUMENT_VERGE_M + 0.02), SQUARE, null).moved, 0);
});

test('a monument on the carriageway is stood beside it, straight off the road, the shortest way', () => {
  // 4 game metres south of the centre line (10 real metres): the road is 11 m wide, its footprint 6 m.
  const o = standing(200, 4), r = C.clearOfRoad(STRAIGHT, o, SQUARE, null), [x, z] = gameXZ(r);
  assert.equal(r.clear, true);
  close(x, 200, 0.02, 'it does not slide along the road');
  close(z, 5.5 + 3 + C.MONUMENT_VERGE_M, 0.02, 'half the road, half of itself, the verge');
  close(r.moved, (5.5 + 3 + C.MONUMENT_VERGE_M - 4) * 2.5, 0.05, 'moved, in real metres');
  close(r.room, C.MONUMENT_VERGE_M, 0.02, 'the room left');
  assert.ok(C.roadRoom(STRAIGHT, { ...o, lat: r.lat, lon: r.lon }, SQUARE) >= C.MONUMENT_VERGE_M - 0.01);
  // The other side of the road: it stays on its own side.
  close(gameXZ(C.clearOfRoad(STRAIGHT, standing(200, -4), SQUARE, null))[1], -(5.5 + 3 + C.MONUMENT_VERGE_M), 0.02);
  // On the centre line itself: to the left of the way the road goes (north of a road going east), always the same.
  const mid = C.clearOfRoad(STRAIGHT, standing(200, 0), SQUARE, null);
  close(gameXZ(mid)[1], -(5.5 + 3 + C.MONUMENT_VERGE_M), 0.02);
  assert.deepEqual(plain(C.clearOfRoad(STRAIGHT, standing(200, 0), SQUARE, null)), plain(mid));
  // The same place found again from the file's own numbers (a circuit opened again finds its monument where it left it).
  assert.ok(C.distance(r.lat, r.lon, C.clearOfRoad(STRAIGHT, { ...o, lat: Math.round(o.lat * 1e7) / 1e7, lon: Math.round(o.lon * 1e7) / 1e7 }, SQUARE, null).lat, r.lon) < 0.3);
});

test('a monument of a traffic island keeps clear of both roads', () => {
  // The course comes down from the north-west, turns at (200, 0) and leaves to the east: the monument in the corner.
  const bend = course([[100, -100], [150, -50], [200, 0], [250, 0], [300, 0], [400, 0]]);
  const o = standing(204, -6), r = C.clearOfRoad(bend, o, SQUARE, null);
  assert.ok(C.roadRoom(bend, o, SQUARE) < 0, 'on the road where it stands');
  assert.equal(r.clear, true);
  assert.ok(C.roadRoom(bend, { ...o, lat: r.lat, lon: r.lon }, SQUARE) >= C.MONUMENT_VERGE_M - 0.01, 'clear of both');
  assert.ok(r.moved <= C.MONUMENT_SHIFT_M);
  // A loop: its last point joins the first, and that stretch counts.
  const loop = course([[0, 0], [200, 0], [200, 200], [0, 200]], 11, 'loop');
  assert.ok(C.roadRoom(loop, standing(0, 100), SQUARE) < 0, 'on the stretch that closes the loop');
  assert.ok(C.clearOfRoad(loop, standing(0, 100), SQUARE, null).moved > 10);
});

test('no room within reach: the monument stays at its place, and that is said', () => {
  // Roads 12 m apart, back and forth: 1 m between two carriageways, everywhere within reach.
  const rows = [];
  for (let k = -8; k <= 8; k++) rows.push(k % 2 ? [[300, k * 12], [0, k * 12]] : [[0, k * 12], [300, k * 12]]);
  const maze = course(rows.flat());
  const o = standing(150, 3), r = plain(C.clearOfRoad(maze, o, SQUARE, null));
  assert.deepEqual([r.lat, r.lon, r.moved, r.clear], [o.lat, o.lon, 0, false]);
  assert.ok(r.room < 0);
});

test('a monument turned towards the road takes its heading where it ends up', () => {
  const seen = [];
  const r = C.clearOfRoad(STRAIGHT, standing(200, 4, { heading: 77 }), SQUARE, (lat, lon) => { seen.push([lat, lon]); return 0; });
  assert.equal(r.heading, 0);
  assert.deepEqual(seen[seen.length - 1], [r.lat, r.lon], 'asked for the place it returns');
  // No answer (too far from the course to face it): its own heading.
  assert.equal(C.clearOfRoad(STRAIGHT, standing(200, 4, { heading: 77 }), SQUARE, () => null).heading, 77);
});

test('an object of the monument\'s kind near it is the monument, each object for one monument', () => {
  const twin = { id: 'kampot-equestrian-statue-2', kind: STATUE.kind, lat: at(20, 0).lat, lon: at(20, 0).lon, heading: null, size: 1 };
  const known = C.knownMonuments([STATUE, twin], []);
  // Stood 40 m off by the editor, or moved by the author: still the statue, nothing is added.
  const moved = { kind: STATUE.kind, ...at(-40, 5), heading: 29, size: 1 };
  assert.deepEqual(plain(C.monumentObjects([moved], [known[0]])), [0]);
  assert.equal(C.monumentsToPlace([moved], road(13), [known[0]], [], null).add.length, 0);
  assert.equal(C.monumentOf(moved, known).id, STATUE.id, 'the nearest of its kind');
  // Beyond MONUMENT_SAME_M it is another object: the monument is placed.
  const away = { kind: STATUE.kind, ...at(-(C.MONUMENT_SAME_M + 5), 0), heading: 0, size: 1 };
  assert.equal(C.monumentsToPlace([away], road(13), [known[0]], [], null).add.length, 1);
  // Two monuments of the same kind 20 m apart, one object: it stands for the nearer, the other is placed.
  const one = { kind: STATUE.kind, ...at(18, 0), heading: 0, size: 1 };
  assert.deepEqual(plain(C.monumentObjects([one], known)), [-1, 0]);
  const r = C.monumentsToPlace([one], road(13), known, [], () => 0);
  assert.deepEqual(plain(r.add.map((o) => [o.lat, o.lon])), [[STATUE.lat, STATUE.lon]]);
  // Another kind, a stand-in: never a modelled monument's object.
  assert.deepEqual(plain(C.monumentObjects([{ kind: 'palm_a', lat: S.lat, lon: S.lon }, { kind: C.MONUMENT_PENDING, lat: S.lat, lon: S.lon }], known)), [-1, -1]);
});
