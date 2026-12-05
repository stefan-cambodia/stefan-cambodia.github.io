// Where a monument stands (core, section 15): the mean of the photos' distinct
// GPS positions, then what OpenStreetMap has around it. The rules are Chantrea
// 3D Factory's, and so are the cases: test/fixtures/geo/*.json are its
// tests/cases/geo (v1, invented places round a made-up point), copied as they
// are; its own code is held to the same files (tests/test_geo_cases.py there).
// When the Factory makes them again, copy them again.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { loadCore, plain, TOOL_DIR } from './helpers.mjs';

const C = loadCore();
const DIR = new URL('test/fixtures/geo/', TOOL_DIR);
const CASES = fs.readdirSync(DIR).filter((n) => n.endsWith('.json')).sort().map((n) => JSON.parse(fs.readFileSync(new URL(n, DIR), 'utf8')));

test('the Factory\'s shared cases are here', () => {
  assert.ok(CASES.length >= 5);
  CASES.forEach((c) => assert.equal(c.v, 1, c.case));
});

CASES.forEach((c) => {
  test('shared case « ' + c.case + ' »: the same place, question, candidates and choice as the Factory', () => {
    const inp = c.input, exp = c.expected;
    const gps = C.geoFix(inp.photos, inp.photos_total);
    Object.keys(exp.gps).forEach((k) => assert.equal(gps[k], exp.gps[k], 'gps.' + k));
    const q = C.snapQuery(gps.lat, gps.lon, gps.uncertainty_m);
    assert.equal(q.text, exp.query.text);
    assert.equal(q.radius_m, exp.query.radius_m);
    assert.equal(q.radius_in_query, exp.query.radius_in_query);
    const found = C.snapSearch(inp.overpass_response, gps.lat, gps.lon, gps.uncertainty_m);
    assert.equal(found.radius_m, exp.query.radius_m);
    assert.deepEqual(plain(found.candidates.map((k) => ({ element: k.element, what: k.what, name: k.name, lat: k.lat, lon: k.lon, distance_m: k.distance_m }))), exp.candidates);
    assert.equal(found.auto, exp.auto);
  });
});

test('a set of photos: positions repeated count once, photos without a position are left out', () => {
  const p = { lat: 10.6, lon: 104.18 }, q = { lat: 10.6001, lon: 104.18 };
  const fix = C.geoFix([p, p, p, p, q, { lat: 0, lon: 0 }, { lat: null, lon: 104 }, { lat: 91, lon: 0 }, null], 12);
  assert.equal(fix.distinct_fixes, 2);
  assert.equal(fix.photos_with_gps, 5);
  assert.equal(fix.photos, 12);
  assert.equal(fix.lat, 10.60005);                      // the middle of the two, not four fifths of the way to the first
  assert.equal(fix.lon, 104.18);
  assert.ok(Math.abs(fix.spread_m - 5.6) < 0.11, String(fix.spread_m));
  assert.equal(fix.uncertainty_m, fix.spread_m);
  assert.equal(C.geoFix([], 3), null);
  assert.equal(C.geoFix([{ lat: 0, lon: 0 }], 1), null);
  // One photo: its own place, known to 5 m at best.
  assert.deepEqual(plain(C.geoFix([p], 1)), { lat: 10.6, lon: 104.18, uncertainty_m: 5, spread_m: 0, photos_with_gps: 1, photos: 1, distinct_fixes: 1 });
});

test('the flat distance is the Factory\'s: 6,378,137 m, the cosine of the latitude of departure', () => {
  assert.ok(Math.abs(C.flatDistance(0, 0, 0, 0.001) - 111.3195) < 0.001);
  assert.ok(Math.abs(C.flatDistance(60, 0, 60, 0.001) - 55.6597) < 0.001);
  assert.ok(Math.abs(C.flatDistance(10, 104, 10.001, 104) - 111.3195) < 0.001);
});

test('an answer\'s elements: what they are, their middle, their names', () => {
  const data = { elements: [
    { type: 'way', id: 7, tags: { junction: 'roundabout', name: 'Rond-point', 'name:km': 'រង្វង់មូល' },
      geometry: [{ lat: 10, lon: 104 }, { lat: 10.0002, lon: 104 }, { lat: 10.0002, lon: 104.0002 }, { lat: 10, lon: 104.0002 }, { lat: 10, lon: 104 }] },
    { type: 'relation', id: 9, tags: { amenity: 'place_of_worship', 'name:en': 'Pagoda', 'name:fr': 'Pagode' }, bounds: { minlat: 10.0003, maxlat: 10.0005, minlon: 104.0003, maxlon: 104.0005 } },
    { type: 'node', id: 3, lat: 10.0001, lon: 104.0001, tags: { historic: 'memorial', memorial: 'statue', wikidata: 'Q1' } },
    { type: 'node', id: 3, lat: 10.0001, lon: 104.0001, tags: { historic: 'memorial' } },        // the same element twice: once
    { type: 'node', id: 4, lat: 10.0001, lon: 104.0001, tags: { shop: 'bakery' } },               // not something a monument is
    { type: 'way', id: 5, tags: { historic: 'monument' } },                                        // no place
    null ] };
  const found = C.snapCandidates(data, 10.0001, 104.0001);
  // The ring's middle and the node are the same place: at the same distance the roundabout comes first.
  assert.deepEqual(plain(found.map((k) => k.element)), ['way/7', 'node/3', 'relation/9']);
  assert.equal(found[1].what, 'mémorial');                // the first tag of the list it carries, not « statue »
  assert.equal(found[1].wikidata, 'Q1');
  assert.equal(found[1].distance_m, 0);
  assert.deepEqual([found[0].lat, found[0].lon, found[0].distance_m], [10.0001, 104.0001, 0]);   // the ring's closing node counted once
  assert.equal(found[0].name, 'Rond-point');
  assert.equal(found[0].names['name:km'], 'រង្វង់មូល');                           // the Khmer name is kept
  assert.equal(found[2].name, 'Pagode');                                        // French, else English, else the local name
  assert.deepEqual([found[2].lat, found[2].lon], [10.0004, 104.0004]);
  assert.equal(C.snapName({ 'name:km': 'វត្ត' }), 'វត្ត');
  assert.equal(C.snapName({}), null);
  assert.deepEqual(plain(C.snapCandidates(null, 10, 104)), []);
  assert.deepEqual(plain(C.snapCandidates({ elements: 'x' }, 10, 104)), []);
});

test('taken without asking only inside the uncertainty; twelve candidates shown at most', () => {
  const els = [];
  for (let i = 0; i < 20; i++) els.push({ type: 'node', id: 100 + i, lat: 10 + (i + 1) * 0.00005, lon: 104, tags: { tourism: 'artwork' } });
  const far = C.snapSearch({ elements: els }, 10, 104, 5);            // the nearest is 5.6 m away
  assert.equal(far.auto, null);
  assert.equal(far.candidates.length, 12);
  assert.equal(far.candidates[0].element, 'node/100');
  assert.equal(far.radius_m, 30);
  assert.equal(C.snapSearch({ elements: els }, 10, 104, 5.6).auto, 'node/100');     // at the edge: inside
  assert.equal(C.snapSearch({ elements: [] }, 10, 104, 5).auto, null);
  assert.equal(C.snapQuery(10, 104, 5).radius_in_query, 30);
  assert.equal(C.snapQuery(10, 104, 5.1).radius_in_query, 31);        // rounded up in the question
  assert.ok(C.snapQuery(-10.5, 104.25, 5).text.includes('nwr(around:30,-10.500000,104.250000)["junction"="roundabout"];'));
});
