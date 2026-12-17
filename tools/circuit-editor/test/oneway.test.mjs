// One-way roads as the map has them: a dual carriageway is driven up one side and
// down the other (C.route keeps way.oneway, rings excepted), and a waypoint put on
// one carriageway stands on the other when that makes the course shorter
// (C.twinOf, C.pickCarriageways). Where no way keeps the one ways, the course is
// found as before. Kep's National Road 33A is two one-way roads 18 to 22 m apart.
import test from 'node:test';
import assert from 'node:assert/strict';
import { loadCore, graphOf, routeThrough } from './helpers.mjs';

const C = loadCore();
const g = graphOf('kep-roundabouts.overpass.json.gz');
const A = C.DEFAULT_ALLOWED;
const OLD = [[10.4891352, 104.2891142], [10.479732693371972, 104.29179755505713], [10.48935071938806, 104.28939630239996]];
const OUT_AND_BACK = [...OLD, [10.487900637126408, 104.29207272991412], [10.485592909982207, 104.29317570902077],
  [10.486590625279797, 104.29270590069478]];
const wayOf = (e) => g.ways[g.edgeWay[e]];

test('the OSM oneway tag is read, a ring is never one way', () => {
  assert.equal(C.onewayOf('yes'), 1);
  assert.equal(C.onewayOf('-1'), -1);
  assert.equal(C.onewayOf('no'), 0);
  assert.equal(C.onewayOf(undefined), 0);
  // The boulevard's two carriageways, as OSM has them.
  for (const id of [371547152, 548155624]) assert.equal(g.ways[g.wayIndex.get(id)].oneway, 1, `way ${id}`);
  assert.ok(g.ways.filter((w) => w.ring).every((w) => w.oneway === 0));
});

test('a course never runs a one-way road against its way when another way exists', () => {
  const { route } = routeThrough(g, OUT_AND_BACK, 'loop', A, 60);
  assert.ok(route.ok);
  for (const leg of route.legs) {
    for (let i = 1; i + 1 < leg.seg.length; i++) {
      const e = leg.seg[i], w = wayOf(e);
      if (!w.oneway) continue;
      // The stretch from point i to i + 1 walks edge e from one end to the other.
      const fromA = C.distance(leg.lat[i], leg.lon[i], g.lat[g.edgeA[e]], g.lon[g.edgeA[e]]) < 0.01;
      assert.equal(fromA, w.oneway === 1, `edge ${e} of way ${w.id} walked against its one way`);
    }
  }
});

test('out and back on a dual carriageway: one side down, the other up, no U-turn on the road', () => {
  const { route } = routeThrough(g, OUT_AND_BACK, 'loop', A, 60);
  assert.ok(route.ok);
  const used = new Set();
  route.legs.forEach((l) => l.seg.forEach((e) => { if (wayOf(e).name === 'National Road 33A') used.add(wayOf(e).id); }));
  assert.ok(used.size >= 2, 'both carriageways are driven');
  // The course stays within 6.4 km: before, the third waypoint's leg went round the whole boulevard again.
  assert.ok(route.length < 6400, `length ${route.length}`);
});

test('a waypoint stands on the other carriageway when that is shorter, never off its road', () => {
  const wps = OUT_AND_BACK.map(([la, lo]) => C.snap(g, la, lo, 60, A));
  const twins = wps.map((p) => C.twinOf(g, p, A));
  assert.equal(twins.filter(Boolean).length, 3, 'the three waypoints on the boulevard have a twin');
  twins.forEach((t, i) => { if (t) { assert.ok(t.dist < C.TWIN_M); assert.notEqual(wayOf(t.edge), wayOf(wps[i].edge)); } });
  const pick = C.pickCarriageways(g, wps, 'loop', A, null);
  assert.equal(pick.length, wps.length);
  const same = (p, q) => q && p.edge === q.edge && p.t === q.t;
  pick.forEach((p, i) => assert.ok(same(p, wps[i]) || same(p, twins[i]), `waypoint ${i}`));
});

test('without one-way roads near its waypoints a course is what it was', () => {
  const { route } = routeThrough(g, OLD, 'loop', A, 60);
  assert.ok(route.ok);
  const wps = OLD.map(([la, lo]) => C.snap(g, la, lo, 60, A));
  assert.deepEqual(C.pickCarriageways(g, wps, 'loop', A, null), wps);
});
