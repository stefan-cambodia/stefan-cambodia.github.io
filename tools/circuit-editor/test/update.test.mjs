// « Mettre à jour les circuits publiés » (core): a published circuit brought up
// to this computer's recipes, nothing else of its file changed, and the
// catalogue entries dated anew so that the games offer them as updates.
import test from 'node:test';
import assert from 'node:assert/strict';
import { loadCore, plain, readJsonFixture } from './helpers.mjs';

const C = loadCore();
const PART = { t: 'box', at: [0, 0, 0], size: [1, 2, 1], color: '#aa3322' };
function recipe(name, updated, h) {
  const r = { name: name, hit: 'solid', parts: [Object.assign({}, PART, { size: [1, h || 2, 1] })], by: 'Chantrea Systems' };
  if (updated) r.updated = updated;
  return plain(C.cleanRecipe(r));
}
// A published circuit with two objects made of data, as the editor writes it.
function published(kinds) {
  const t = readJsonFixture('sample-stage.cambotrack.json');
  t.objects = { v: 1, made: '2026-12-06T12:09:44Z', items: Object.keys(kinds).map((k, i) => [k, 10 + i, -20, 90, 1]) };
  t.recipes = { v: 1, kinds: kinds };
  return C.serializeTrack(t);
}
const OLD = recipe('Rond-point', '2026-12-06T01:45:46Z', 4.95);
const NEW = recipe('Rond-point', '2026-12-10T11:14:41Z', 4.74);
const SCOOTER = recipe('Scooter', '2026-12-05T06:20:51Z', 1);

test('a newer recipe replaces the one of the file, and nothing else of the file moves', () => {
  const text = published({ rdpoint: OLD, scooter: SCOOTER });
  const u = plain(C.recipeUpdate(text, { rdpoint: NEW, scooter: SCOOTER, other: NEW }, null));
  assert.deepEqual(u.kinds, [{ id: 'rdpoint', name: 'Rond-point' }]);
  const a = JSON.parse(text), b = JSON.parse(u.text);
  assert.deepEqual(b.recipes, { v: 1, kinds: { rdpoint: NEW, scooter: SCOOTER } });
  assert.deepEqual(Object.keys(b.recipes.kinds), ['rdpoint', 'scooter'], 'the kinds keep their order');
  delete a.recipes; delete b.recipes;
  assert.deepEqual(b, a);
  // One line of the text changes: the recipes'.
  const la = text.split('\n'), lb = u.text.split('\n');
  assert.equal(la.length, lb.length);
  assert.deepEqual(la.map((l, i) => l === lb[i] ? '' : l.slice(0, 13)).filter(Boolean), ['  "recipes": ']);
  // The road and its hash stay: the games see the same circuit, its records kept.
  assert.equal(C.trackHash(JSON.parse(u.text)), JSON.parse(text).hash);
  assert.equal(JSON.parse(u.text).hash, JSON.parse(text).hash);
  assert.ok(C.recipesOk(JSON.parse(u.text).recipes), 'the field is one the editor writes');
});

test('never an older recipe, nor the same one, nor one without a date over a dated one', () => {
  const text = published({ rdpoint: NEW });
  assert.equal(C.recipeUpdate(text, { rdpoint: OLD }, null), null, 'older');
  assert.equal(C.recipeUpdate(text, { rdpoint: NEW }, null), null, 'the same');
  assert.equal(C.recipeUpdate(text, { rdpoint: recipe('Rond-point', '2026-12-10T11:14:41Z', 3) }, null), null, 'the same date: the published one stays');
  assert.equal(C.recipeUpdate(text, { rdpoint: recipe('Rond-point', '', 3) }, null), null, 'no date');
  assert.equal(C.recipeUpdate(text, {}, null), null, 'not on this computer');
  // A file's recipe without a date is older than any dated one.
  const undated = published({ rdpoint: recipe('Rond-point', '', 3) });
  assert.deepEqual(plain(C.recipeUpdate(undated, { rdpoint: OLD }, null)).kinds, [{ id: 'rdpoint', name: 'Rond-point' }]);
});

test('only the recipes asked for (the packet of the drop box)', () => {
  const S2 = recipe('Scooter', '2026-12-11T00:00:00Z', 1.1);
  const text = published({ rdpoint: OLD, scooter: SCOOTER });
  const u = plain(C.recipeUpdate(text, { rdpoint: NEW, scooter: S2 }, ['scooter']));
  assert.deepEqual(u.kinds, [{ id: 'scooter', name: 'Scooter' }]);
  assert.deepEqual(JSON.parse(u.text).recipes.kinds, { rdpoint: OLD, scooter: S2 });
  assert.equal(C.recipeUpdate(text, { rdpoint: NEW, scooter: S2 }, ['statue']), null);
  const both = plain(C.recipeUpdate(text, { rdpoint: NEW, scooter: S2 }, null));
  assert.deepEqual(both.kinds.map((k) => k.id), ['rdpoint', 'scooter']);
});

test('what is not a published circuit with recipes is left alone', () => {
  assert.equal(C.recipeUpdate('{"format": "cambotrack"', { rdpoint: NEW }, null), null, 'cut short');
  assert.equal(C.recipeUpdate('{"format": "cambotrack-catalog", "tracks": []}', { rdpoint: NEW }, null), null, 'the catalogue');
  const t = readJsonFixture('sample-stage.cambotrack.json');
  assert.equal(C.recipeUpdate(C.serializeTrack(t), { rdpoint: NEW }, null), null, 'no recipes');
  t.recipes = { v: 2, kinds: { rdpoint: OLD } };
  assert.equal(C.recipeUpdate(C.serializeTrack(t), { rdpoint: NEW }, null), null, 'recipes of another version');
  t.recipes = { v: 1, kinds: [OLD] };
  assert.equal(C.recipeUpdate(C.serializeTrack(t), { rdpoint: NEW }, null), null, 'kinds not an object');
});

test('the catalogue: only those entries get the new date, the rest stays as it was', () => {
  const cat = {
    format: 'cambotrack-catalog', version: 1, updated: '2026-12-06T12:10:21Z', tracks: [
      { id: 'a', name: 'A', file: 'a.cambotrack.json', hash: 'x'.repeat(64), kind: 'loop', laps: 1, length_game_m: 100, climb_m: 0, games: ['3d_buggy'], author: '', updated: '2026-11-26T15:00:00Z', bbox: [1, 2, 3, 4] },
      { id: 'test5', name: 'test5', file: 'test5.cambotrack.json', hash: 'y'.repeat(64), kind: 'stage', laps: 1, length_game_m: 1014.2, climb_m: 13.5, games: ['3d_buggy'], author: 'sdg', updated: '2026-12-06T12:10:21Z', bbox: [5, 6, 7, 8] }
    ]
  };
  const before = JSON.stringify(cat);
  const out = plain(C.touchCatalog(cat, ['test5'], '2026-12-10T13:25:30Z'));
  assert.equal(JSON.stringify(cat), before, 'the catalogue given is not changed');
  assert.equal(out.updated, '2026-12-10T13:25:30Z');
  assert.deepEqual(out.tracks[0], cat.tracks[0]);
  assert.deepEqual(out.tracks[1], Object.assign({}, cat.tracks[1], { updated: '2026-12-10T13:25:30Z' }));
  assert.deepEqual(Object.keys(out.tracks[1]), Object.keys(cat.tracks[1]), 'the fields keep their order');
  assert.equal(C.serializeCatalog(out).split('\n').length, C.serializeCatalog(cat).split('\n').length);
  assert.throws(() => C.touchCatalog(null, ['test5'], 'x'), /bad_catalog/);
  assert.throws(() => C.touchCatalog({ format: 'other', tracks: [] }, ['test5'], 'x'), /bad_catalog/);
});
