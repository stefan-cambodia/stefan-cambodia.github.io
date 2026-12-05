// Objects arriving from Chantrea 3D Factory (core, section 16): a packet of its
// drop box read, its state written back, the monuments kept on this computer.
// The packet's format is the Factory's (its exporters/circuit_editor.py, v1).
import test from 'node:test';
import assert from 'node:assert/strict';
import { loadCore, plain } from './helpers.mjs';

const C = loadCore();
const PART = { t: 'box', at: [0, 0, 0], size: [1, 1, 1], color: '#aa3322' };
// A packet as the Factory builds it, and its text as Python writes it
// (json.dumps(indent=1, ensure_ascii=False): 2.0 stays 2.0, « revision » comes last).
function packet(over) {
  return Object.assign({ v: 1, type: 'chantrea-object', kind: 'rond_point_globe', name: 'Rond-point au globe', made: '2026-12-05T04:10:00Z',
    by: 'chantrea-3d-factory', credit: 'Chantrea Systems',
    recipe: { name: 'Rond-point au globe', hit: 'solid', parts: [PART, Object.assign({}, PART, { t: 'sphere', at: [0, 1, 0] })], by: 'Chantrea Systems' },
    landmark: { id: 'rond-point-globe', kind: 'rond_point_globe', lat: 10.6005042, lon: 104.1821354, heading: null, size: 1, photo: '20261205_071531.heic',
      osm: 'node/6179966386', added: '2026-12-05' },
    position: { source_kind: 'osm', source: 'OpenStreetMap node/6179966386, monument, à 9.5 m de la position GPS', uncertainty_m: 2.0,
      attribution: '© OpenStreetMap contributors (ODbL)' },
    model: { factory_ref: 'rdpoint', method: 'photogrammétrie', measured: true, scale: 'échelle mesurée', size_m: [2.6, 2.4, 2.3], parts: 2, cost: 60,
      f_score: { '1%': 0.7 }, game_check: { ok: true, parts: 2, parts_kept: 2, game_revision: '3088fa3' } },
    picture: 'rond_point_globe.png', preview: 'rond_point_globe-apercu.png', status: 'new', taken: null, revision: 3 }, over || {});
}
const PY = ['{', ' "v": 1,', ' "type": "chantrea-object",', ' "kind": "scooter",', ' "name": "Honda Wave 110",', ' "recipe": {', '  "name": "Honda Wave 110",',
  '  "parts": [', '   {', '    "t": "box",', '    "at": [', '     -0.69,', '     0.0,', '     0.01', '    ],', '    "size": [', '     0.13,', '     0.07,', '     0.04',
  '    ],', '    "color": "#4c4345"', '   }', '  ],', '  "by": "Chantrea Systems"', ' },', ' "landmark": null,', ' "position": null,', ' "model": {',
  '  "size_m": [', '   1.81,', '   1.0,', '   0.66', '  ],', '  "status": "not this one"', ' },', ' "picture": "scooter.png",', ' "preview": "scooter-apercu.png",',
  ' "status": "new",', ' "taken": null,', ' "revision": 1', '}'].join('\n');

test('a packet with its monument: the recipe, the place, where the place comes from', () => {
  const r = C.cleanPacket(packet(), 'rond_point_globe.json');
  assert.equal(r.why, '');
  const p = r.packet;
  assert.equal(p.kind, 'rond_point_globe');
  assert.equal(p.name, 'Rond-point au globe');
  assert.equal(p.revision, 3);
  assert.equal(p.credit, 'Chantrea Systems');
  assert.equal(p.recipe.by, 'Chantrea Systems');
  assert.equal(p.recipe.updated, '2026-12-05T04:10:00Z');           // a recipe taken says when it was made
  assert.equal(p.parts, 2);
  assert.equal(p.sent, 2);
  assert.equal(p.cost, C.recipeCost(p.recipe));
  assert.deepEqual(plain(p.landmark), { id: 'rond-point-globe', kind: 'rond_point_globe', lat: 10.6005042, lon: 104.1821354, heading: null, size: 1,
    photo: '20261205_071531.heic', osm: 'node/6179966386', added: '2026-12-05' });
  assert.deepEqual(plain(p.position), { source_kind: 'osm', source: 'OpenStreetMap node/6179966386, monument, à 9.5 m de la position GPS', uncertainty_m: 2,
    attribution: '© OpenStreetMap contributors (ODbL)' });
  assert.deepEqual(plain(p.model), { method: 'photogrammétrie', measured: true, size_m: [2.6, 2.4, 2.3], built: true, game: '3088fa3' });
  assert.deepEqual([p.picture, p.preview, p.status, p.taken], ['rond_point_globe.png', 'rond_point_globe-apercu.png', 'new', null]);
});

test('a packet without a place is a recipe alone', () => {
  const p = C.cleanPacket(packet({ kind: 'scooter', landmark: null, position: null, picture: 'scooter.png', preview: null }), 'scooter.json').packet;
  assert.equal(p.landmark, null);
  assert.equal(p.position, null);
  assert.equal(p.placeBad, false);
  assert.deepEqual([p.picture, p.preview], ['scooter.png', '']);
});

test('what cannot be a packet says why; what is wrong inside is left out', () => {
  const why = (d, f) => { const r = C.cleanPacket(d, f); assert.equal(r.packet, null); assert.ok(r.why.length > 10); return r.why; };
  why(null, 'x.json');
  why([], 'x.json');
  why(packet({ type: 'other' }), 'rond_point_globe.json');
  why(packet({ v: 2 }), 'rond_point_globe.json');
  why(packet({ kind: 'Rond Point' }), 'Rond Point.json');
  why(packet({ kind: 'monument_pending' }), 'monument_pending.json');
  why(packet(), 'autre.json');                                       // the file is not its kind's
  why(packet(), 'rond_point_globe.json.part');
  why(packet({ recipe: { name: 'x', parts: [{ t: 'cube' }] } }), 'rond_point_globe.json');
  assert.notEqual(why(packet({ v: 2 }), 'rond_point_globe.json'), why(packet({ recipe: null }), 'rond_point_globe.json'));
  // Pictures are the two the format names, nothing else is ever read.
  const odd = C.cleanPacket(packet({ picture: '../secret.png', preview: 'other.png' }), 'rond_point_globe.json').packet;
  assert.deepEqual([odd.picture, odd.preview], ['', '']);
  // A place that is not this object's, or not a place: the recipe is still good.
  const off = C.cleanPacket(packet({ landmark: { id: 'x', kind: 'other_kind', lat: 10, lon: 104 } }), 'rond_point_globe.json').packet;
  assert.deepEqual([off.landmark, off.placeBad, off.position], [null, true, null]);
  assert.equal(C.cleanPacket(packet({ landmark: { id: 'x', kind: 'rond_point_globe', lat: 'north', lon: 104 } }), 'rond_point_globe.json').packet.placeBad, true);
  // A source the editor does not know is « by hand »; an element that is not one is dropped.
  const hand = C.cleanPacket(packet({ position: { source_kind: 'dowsing', uncertainty_m: -1 }, landmark: Object.assign({}, packet().landmark, { osm: 'node/abc', added: 'yesterday' }) }), 'rond_point_globe.json').packet;
  assert.deepEqual([hand.position.source_kind, hand.position.uncertainty_m, hand.landmark.osm, hand.landmark.added], ['manual', null, '', '']);
  // A state the editor does not know is new; a state keeps its date and its note.
  assert.equal(C.cleanPacket(packet({ status: 'lost' }), 'rond_point_globe.json').packet.status, 'new');
  const done = C.cleanPacket(packet({ status: 'refused', taken: { date: '2026-12-05T08:00:00Z', note: 'trop grand' } }), 'rond_point_globe.json').packet;
  assert.deepEqual(plain(done.taken), { date: '2026-12-05T08:00:00Z', note: 'trop grand' });
  // More parts than a recipe may hold: the packet says how many were sent, how many are kept.
  const many = packet(); many.recipe.parts = Array.from({ length: 230 }, () => PART);
  const kept = C.cleanPacket(many, 'rond_point_globe.json').packet;
  assert.deepEqual([kept.sent, kept.parts], [230, 200]);
});

test('the state written back changes two entries of the Factory\'s text and nothing else', () => {
  const taken = C.packetStamp(PY, 'taken', '2026-12-05T07:00:00Z', 'Recette rangée dans la bibliothèque : « Honda Wave 110 ».');
  const a = PY.split('\n'), b = taken.split('\n');
  const changed = b.filter((l) => a.indexOf(l) < 0);
  // (the closing « }, » of the new entry is a line the text had already)
  assert.deepEqual(changed, [' "status": "taken",', ' "taken": {', '  "date": "2026-12-05T07:00:00Z",', '  "note": "Recette rangée dans la bibliothèque : « Honda Wave 110 »."']);
  assert.equal(b.length, a.length + 3);
  assert.ok(taken.includes('     0.0,\n') && taken.includes('   1.0,\n'), 'the numbers keep the text Python gave them');
  assert.ok(taken.includes('  "status": "not this one"'), 'only the packet\'s own status changes');
  assert.ok(taken.endsWith(' "revision": 1\n}'));
  const d = JSON.parse(taken);
  assert.deepEqual([d.status, d.taken.date, d.revision, d.model.status], ['taken', '2026-12-05T07:00:00Z', 1, 'not this one']);
  // Read again by the editor: taken, with its note.
  assert.equal(C.cleanPacket(d, 'scooter.json').packet.status, 'taken');
  // Stamped again (refused, then new again): still two entries, and back to the text it was.
  const refused = C.packetStamp(taken, 'refused', '2026-12-05T08:00:00Z', 'La selle est "trop" haute\net de travers.');
  assert.equal(JSON.parse(refused).taken.note, 'La selle est "trop" haute\net de travers.');
  assert.equal(refused.split('\n').length, taken.split('\n').length);
  assert.equal(C.packetStamp(refused, 'new'), PY);
  // A long note is cut, not refused.
  assert.equal(JSON.parse(C.packetStamp(PY, 'refused', '2026-12-05T08:00:00Z', 'x'.repeat(900))).taken.note.length, 300);
});

test('a text that is not the Factory\'s is written again whole, the same values', () => {
  const flat = JSON.stringify(packet());
  const out = C.packetStamp(flat, 'taken', '2026-12-05T07:00:00Z', 'ok');
  const d = JSON.parse(out), want = packet({ status: 'taken', taken: { date: '2026-12-05T07:00:00Z', note: 'ok' } });
  assert.deepEqual(d, want);
  assert.equal(C.packetStamp(flat + '\n', 'taken', 'd', 'n').endsWith('\n'), true);
  assert.equal(C.packetStamp('not json', 'taken', 'd', 'n'), null);
  assert.equal(C.packetStamp('{"type":"other"}', 'taken', 'd', 'n'), null);
  assert.equal(C.packetStamp(flat, 'lost', 'd', 'n'), null);
});

test('a monument kept on this computer: a landmark, its name, where its place comes from', () => {
  const m = C.cleanLocalLandmark({ id: 'rond-point-globe', kind: 'rond_point_globe', lat: 10.6005, lon: 104.1821, heading: null, size: 1, photo: 'p.heic',
    osm: 'node/6179966386', added: '2026-12-05', name: 'Seals with globe & heart', name_km: 'រូបសំណាក', source_kind: 'osm', uncertainty_m: 2,
    gps: { lat: 10.60042, lon: 104.18215, uncertainty_m: 16.2 } });
  assert.deepEqual(plain(m), { id: 'rond-point-globe', kind: 'rond_point_globe', lat: 10.6005, lon: 104.1821, heading: null, size: 1, photo: 'p.heic',
    osm: 'node/6179966386', name: 'Seals with globe & heart', name_km: 'រូបសំណាក', source_kind: 'osm', uncertainty_m: 2, added: '2026-12-05',
    gps: { lat: 10.60042, lon: 104.18215, uncertainty_m: 16.2 } });
  assert.equal(C.cleanLocalLandmark({ id: 'x', kind: 'monument_pending', lat: 10, lon: 104 }), null);     // a stand-in is not a model
  assert.equal(C.cleanLocalLandmark({ id: 'x', kind: 'k', lat: 200, lon: 104 }), null);
  const bare = C.cleanLocalLandmark({ id: 'x', kind: 'k', lat: 10, lon: 104, gps: { lat: 10, lon: 104 } });
  assert.deepEqual([bare.source_kind, bare.uncertainty_m, bare.gps.uncertainty_m, bare.osm, bare.name], ['manual', null, 5, '', '']);
  // Known like the monuments of landmarks.js: placed by itself on a course within reach.
  const known = C.knownMonuments([m], []);
  assert.equal(known.length, 1);
  assert.equal(known[0].kind, 'rond_point_globe');
});

test('the row for landmarks.js is written as that file writes its rows', () => {
  assert.equal(C.landmarkLine({ id: 'kampot-equestrian-statue', kind: 'kampot_equestrian_statue', lat: 10.599058, lon: 104.1838276, heading: 29, size: 1,
    photo: '20261201_093838.heic', osm: 'node/6612806308', added: '2026-12-01' }),
    "    { id: 'kampot-equestrian-statue', kind: 'kampot_equestrian_statue', lat: 10.599058, lon: 104.1838276, heading: 29, size: 1,\n" +
    "      photo: '20261201_093838.heic', osm: 'node/6612806308', added: '2026-12-01' }");
  assert.equal(C.landmarkLine({ id: 'a', kind: 'b', lat: 10, lon: 104, heading: null, size: 1.5, photo: "it's.jpg", osm: '', added: '' }),
    "    { id: 'a', kind: 'b', lat: 10, lon: 104, heading: null, size: 1.5,\n      photo: 'its.jpg' }");
  assert.equal(C.landmarkLine({ id: 'a', kind: 'b', lat: 10, lon: 104, heading: null, size: 1, photo: '', osm: '', added: '' }),
    "    { id: 'a', kind: 'b', lat: 10, lon: 104, heading: null, size: 1 }");
});
