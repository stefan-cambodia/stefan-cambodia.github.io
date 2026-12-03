// Objects made of data (core, section 10 c; FORMAT.md, « Objets faits de données »).
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { loadCore, plain, readJsonFixture, validateSchema, readSchema, TOOL_DIR } from './helpers.mjs';

const C = loadCore();
const SAMPLE = readJsonFixture('recipes-sample.json');
const near = (a, b, eps = 1e-6) => Math.abs(a - b) <= eps;
const box = (o = {}) => Object.assign({ t: 'box', at: [0, 0, 0], size: [1, 1, 1], color: '#808080' }, o);
const span = (b) => [b.max[0] - b.min[0], b.max[1] - b.min[1], b.max[2] - b.min[2]];

test('a part: cleaned as the file has it, refused when a number is out of its bounds', () => {
  assert.deepEqual(plain(C.cleanPart({ t: 'cyl', at: [1.234, 0, -0.001], size: [2, 3.456, 2], rot: [0, 0, 0], color: '#AABBCC', m: 'matte', top: 1, sides: 12, extra: 1 })),
    { t: 'cyl', at: [1.23, 0, 0], size: [2, 3.46, 2], color: '#aabbcc' }, 'rounded, defaults left out, unknown fields dropped');
  assert.deepEqual(plain(C.cleanPart({ t: 'cyl', at: [0, 0, 0], size: [1, 1, 1], rot: [0.04, 90.26, -180], color: '#000000', m: 'metal', top: 0, sides: 6 })),
    { t: 'cyl', at: [0, 0, 0], size: [1, 1, 1], rot: [0, 90.3, -180], color: '#000000', m: 'metal', top: 0, sides: 6 });
  assert.equal(plain(C.cleanPart(box({ m: 'velvet' }))).m, undefined, 'an unknown finish is matte');
  for (const bad of [{ t: 'torus' }, { size: [0.01, 1, 1] }, { size: [61, 1, 1] }, { at: [41, 0, 0] }, { at: [0, -5.5, 0] }, { at: [0, 61, 0] }, { color: 'red' }, { color: '#12345' },
    { rot: [181, 0, 0] }, { rot: [0, 0] }, { at: [0, NaN, 0] }, { size: '1' }]) assert.equal(C.cleanPart(box(bad)), null, JSON.stringify(bad));
  assert.equal(C.cleanPart({ t: 'cyl', at: [0, 0, 0], size: [1, 1, 1], color: '#000000', top: 2.5 }), null);
  assert.equal(C.cleanPart({ t: 'cyl', at: [0, 0, 0], size: [1, 1, 1], color: '#000000', sides: 2 }), null);
  assert.equal(C.cleanPart({ t: 'sphere', at: [0, 0, 0], size: [1, 1, 1], color: '#000000', sides: 17 }), null);
  assert.equal(C.cleanPart({ t: 'sphere', at: [0, 0, 0], size: [1, 1, 1], color: '#000000', sides: 7.5 }), null);
});

test('the cost of a part and of a recipe', () => {
  assert.equal(C.partCost(box()), 12);
  assert.equal(C.partCost(box({ t: 'roof' })), 8);
  assert.equal(C.partCost(box({ t: 'cyl' })), 48);
  assert.equal(C.partCost(box({ t: 'cyl', sides: 24, top: 0 })), 96);
  assert.equal(C.recipeRings(12), 8);
  assert.equal(C.recipeRings(6), 4);
  assert.equal(C.recipeRings(16), 11);
  assert.equal(C.partCost(box({ t: 'sphere' })), 192);
  assert.equal(C.recipeCost(SAMPLE.kinds.stupa_blanc), 12 + 64 + 192 + 48 + 8);
});

test('a recipe: bad parts left out, stopped at the last part that fits, none without a part', () => {
  const r = plain(C.cleanRecipe({ name: '  Essai  ', hit: 'soft', by: 'moi', updated: '2026-12-03T10:00:00Z', junk: 1,
    parts: [box(), { t: 'torus' }, box({ color: 'red' }), box({ t: 'roof', at: [0, 1, 0] })] }));
  assert.deepEqual(r, { name: 'Essai', hit: 'soft', parts: [box(), box({ t: 'roof', at: [0, 1, 0] })], by: 'moi', updated: '2026-12-03T10:00:00Z' });
  assert.equal(plain(C.cleanRecipe({ name: 'x', hit: 'solid', parts: [box()] })).hit, undefined, 'solid is the default: not written');
  assert.equal(C.cleanRecipe({ name: 'x', parts: [{ t: 'torus' }] }), null);
  assert.equal(C.cleanRecipe({ name: 'x', parts: [] }), null);
  assert.equal(C.cleanRecipe(null), null);
  // 16 spheres cost 3072: the sixteenth does not fit, nor what follows it.
  const many = C.cleanRecipe({ name: 'x', parts: Array.from({ length: 16 }, () => box({ t: 'sphere' })).concat([box()]) });
  assert.equal(many.parts.length, 15);
  assert.equal(C.recipeCost(many), 2880);
  assert.equal(C.cleanRecipe({ name: 'x', parts: Array.from({ length: 230 }, () => box()) }).parts.length, 200);
  assert.equal(C.cleanRecipe({ name: 'x', parts: [{ t: 'torus' }].concat(Array.from({ length: 230 }, () => box())) }).parts.length, 199,
    'the first 200 of the list are read: a part that is not one takes its place there');
  assert.equal(C.cleanRecipe({ name: 'é'.repeat(80), parts: [box()] }).name.length, 60);
  assert.equal(C.cleanRecipe({ parts: [box()] }).name, 'Objet');
});

test('the shapes: each in its box, on its base', () => {
  const b = C.partBounds(box({ at: [1, 2, 3], size: [4, 5, 6] }));
  assert.deepEqual(plain(b), { min: [-1, 2, 0], max: [3, 7, 6] });
  assert.equal(C.partTriangles(box()).pos.length / 9, 12);
  assert.equal(C.partTriangles(box({ t: 'roof' })).pos.length / 9, 8);
  // A roof: its ridge along X, at the top, over the middle.
  const roof = C.partTriangles(box({ t: 'roof', size: [4, 2, 3] })).pos, top = [];
  for (let i = 0; i < roof.length; i += 3) if (near(roof[i + 1], 2)) top.push([roof[i], roof[i + 2]]);
  assert.ok(top.length > 0 && top.every((q) => near(q[1], 0) && near(Math.abs(q[0]), 2)), 'the ridge runs from -w/2 to w/2 at z = 0');
  // A cylinder of 4 sides is exactly its box; of 12, as wide as its diameter (its faces touch the circle).
  assert.deepEqual(plain(C.partBounds(box({ t: 'cyl', size: [2, 3, 1], sides: 4 }))).min.map((v) => Math.round(v * 1e6) / 1e6), [-1, 0, -0.5]);
  assert.deepEqual(plain(C.partBounds(box({ t: 'cyl', size: [2, 3, 1], sides: 4 }))).max.map((v) => Math.round(v * 1e6) / 1e6), [1, 3, 0.5]);
  const c12 = span(C.partBounds(box({ t: 'cyl', size: [2, 3, 2] })));
  assert.ok(near(c12[0], 2) && near(c12[2], 2) && near(c12[1], 3), 'a face of the polygon faces each axis: ' + c12);
  const c7 = span(C.partBounds(box({ t: 'cyl', size: [2, 3, 2], sides: 7 })));
  assert.ok(c7[0] >= 2 && c7[0] < 2.25, 'circumscribed: never narrower than its diameter (' + c7[0] + ')');
  // A cone ends in a point over the middle of its base; a flaring one is wider at the top.
  const cone = C.partBounds(box({ t: 'cyl', size: [2, 3, 2], top: 0 }));
  assert.ok(near(cone.max[1], 3) && near(cone.min[0], -1));
  assert.ok(near(span(C.partBounds(box({ t: 'cyl', size: [2, 3, 2], top: 2 })))[0], 4));
  // A sphere: the ellipsoid inside its box.
  const s = C.partBounds(box({ t: 'sphere', size: [2, 4, 6] }));
  assert.ok(near(s.min[1], 0) && near(s.max[1], 4) && near(s.max[0], 1) && near(s.max[2], 3) && near(s.min[2], -3), JSON.stringify(s));
  assert.equal(C.partTriangles(box({ t: 'sphere' })).pos.length / 9, 2 * 12 * 8 - 2 * 12, 'the poles are triangles, not quads');
});

test('the normals point outwards', () => {
  for (const p of [box({ size: [2, 3, 4] }), box({ t: 'roof', size: [4, 2, 3] }), box({ t: 'cyl', size: [2, 3, 2] }), box({ t: 'cyl', size: [2, 3, 2], sides: 5, top: 0.3 }),
    box({ t: 'cyl', size: [2, 3, 2], top: 0 }), box({ t: 'sphere', size: [2, 3, 4] })]) {
    const t = C.partTriangles(p), mid = [0, p.size[1] / 2, 0];
    for (let i = 0; i < t.pos.length; i += 9) {
      const c = [0, 1, 2].map((k) => (t.pos[i + k] + t.pos[i + 3 + k] + t.pos[i + 6 + k]) / 3);
      const n = [0, 1, 2].map((k) => t.nor[i + k] + t.nor[i + 3 + k] + t.nor[i + 6 + k]);
      const out = (c[0] - mid[0]) * n[0] + (c[1] - mid[1]) * n[1] + (c[2] - mid[2]) * n[2];
      assert.ok(out > -1e-9, p.t + ' triangle ' + i / 9 + ': ' + out);
    }
  }
});

test('the turn of a part: about the centre of its base, Ry · Rx · Rz, right-handed', () => {
  // ry = 90: +X goes to -Z. A 4 × 1 × 2 box becomes 2 wide and 4 deep, still on its base.
  let b = C.partBounds(box({ size: [4, 1, 2], rot: [0, 90, 0] }));
  assert.ok(near(b.min[0], -1) && near(b.max[0], 1) && near(b.min[2], -2) && near(b.max[2], 2) && near(b.min[1], 0) && near(b.max[1], 1), JSON.stringify(b));
  const m = C.partBasis({ rot: [0, 90, 0] });
  assert.ok(near(m[0], 0) && near(m[6], -1), '+X to -Z');
  // rz = 90: +X goes to +Y (the part stands on its side, turning about its base centre).
  b = C.partBounds(box({ size: [4, 1, 2], rot: [0, 0, 90] }));
  assert.ok(near(b.min[1], -2) && near(b.max[1], 2) && near(b.min[0], -1) && near(b.max[0], 0), JSON.stringify(b));
  // rx = 90: +Y goes to +Z (it lies forward).
  b = C.partBounds(box({ size: [4, 1, 2], rot: [90, 0, 0] }));
  assert.ok(near(b.min[2], 0) && near(b.max[2], 1) && near(b.min[1], -1) && near(b.max[1], 1), JSON.stringify(b));
  // The order: rz first, then rx, then ry.
  const o = C.partBasis({ rot: [90, 90, 90] });
  // +X -> (rz) +Y -> (rx) +Z -> (ry) +X.
  assert.ok(near(o[0], 1) && near(o[3], 0) && near(o[6], 0), JSON.stringify(Array.from(o)));
  // `at` moves it whole.
  b = C.partBounds(box({ at: [10, 2, -3], size: [4, 1, 2], rot: [0, 90, 0] }));
  assert.ok(near(b.min[0], 9) && near(b.max[2], -1) && near(b.min[1], 2));
});

test('the mesh of a recipe: its colours as seen, a part for each triangle', () => {
  const r = C.cleanRecipe(SAMPLE.kinds.stupa_blanc), m = C.recipeMesh(r);
  assert.equal(m.pos.length, m.tris * 9);
  assert.equal(m.nor.length, m.tris * 9);
  assert.equal(m.col.length, m.tris * 9);
  assert.deepEqual(plain(m.col.slice(0, 3)).map((v) => Math.round(v * 255)), [0xd8, 0xd4, 0xc8]);
  assert.equal(m.part[0], 0);
  assert.equal(m.part[m.tris - 1], 4);
  const b = C.recipeBounds(r);
  assert.ok(near(b.min[1], 0) && near(b.max[1], 5.8) && near(b.min[0], -2) && near(b.max[0], 2) && near(b.max[2], 4), JSON.stringify(b));
});

test('a recipe as a row of the library: its size, its middle, its main colours', () => {
  const e = plain(C.recipeEntry('stupa_blanc', C.cleanRecipe(SAMPLE.kinds.stupa_blanc)));
  assert.equal(e.id, 'stupa_blanc');
  assert.equal(e.n, 'Stupa blanc');
  assert.equal(e.g, 'recipes');
  assert.equal(e.f, 'r');
  assert.deepEqual([e.w, e.d, e.h], [4, 6, 5.8]);
  assert.deepEqual([e.cx, e.cz], [0, 1]);
  assert.equal(e.pal[0], '#d8d4c8', 'the base, the drum and the dome are one paint: its shade that covers the most');
  assert.ok(e.pal.length >= 2 && e.pal.length <= 3, String(e.pal));
  // Its footprint on the map follows that size.
  const fp = C.objectFootprint(e, { heading: 0, size: 1 }, 1);
  const xs = fp.corners.map((q) => q[0]), ys = fp.corners.map((q) => q[1]);
  assert.ok(near(Math.max(...xs) - Math.min(...xs), 4) && near(Math.max(...ys) - Math.min(...ys), 6));
});

test('one paint or two, as the game tells them', () => {
  assert.ok(C.samePaint([200, 100, 80], [100, 50, 40]) >= 0, 'a darker shade');
  assert.ok(C.samePaint([200, 100, 80], [210, 110, 90]) >= 0, 'near on every channel');
  assert.equal(C.samePaint([200, 100, 80], [80, 100, 200]), -1);
  assert.equal(C.samePaint([200, 100, 80], [60, 30, 24]), -1, 'more than twice darker');
  assert.equal(C.samePaint([10, 10, 10], [40, 40, 40]), -1, 'too dark to tell the hue');
});

test('the obstacles: low parts, the widest first, a capsule along the long side', () => {
  // A 4 × 1 × 2 box: a capsule 2 wide along X, between x = -1 and 1.
  let caps = plain(C.recipeCapsules({ parts: [box({ size: [4, 1, 2] })] }));
  assert.deepEqual(caps, [[-1, 0, 1, 0, 1, 1]]);
  // Turned a quarter about Y: along Z.
  caps = plain(C.recipeCapsules({ parts: [box({ size: [4, 1, 2], rot: [0, 90, 0] })] }));
  assert.ok(near(caps[0][0], 0) && near(Math.abs(caps[0][1]), 1) && near(caps[0][2], 0) && near(Math.abs(caps[0][3]), 1) && caps[0][4] === 1, JSON.stringify(caps));
  // Moved: its capsule with it. Deeper than wide: along Z.
  caps = plain(C.recipeCapsules({ parts: [box({ at: [5, 0, -3], size: [1, 2, 3] })] }));
  assert.deepEqual(caps, [[5, -4, 5, -2, 0.5, 2]]);
  // Not an obstacle: above 1.6 m, flatter than 0.25 m, thinner than 0.3 m.
  assert.deepEqual(plain(C.recipeCapsules({ parts: [box({ at: [0, 1.6, 0] }), box({ size: [3, 0.25, 3] }), box({ size: [0.2, 2, 0.29] })] })), []);
  assert.equal(C.recipeCapsules({ parts: [box({ at: [0, 1.59, 0] }), box({ size: [3, 0.26, 3] }), box({ size: [0.3, 2, 0.1] })] }).length, 3);
  // A leaning part: the straight rectangle round the corners of its box.
  caps = plain(C.recipeCapsules({ parts: [box({ size: [1, 4, 1], rot: [0, 0, 90] })] }));
  assert.ok(near(caps[0][4], 0.5) && near(caps[0][5], 0.5), JSON.stringify(caps));
  assert.ok(near(Math.min(caps[0][0], caps[0][2]), -3.5) && near(Math.max(caps[0][0], caps[0][2]), -0.5), 'it lies along -X: ' + JSON.stringify(caps));
  // No collision asked: none. Soft ones are the same capsules.
  assert.deepEqual(plain(C.recipeCapsules({ hit: 'none', parts: [box()] })), []);
  assert.equal(C.recipeCapsules({ hit: 'soft', parts: [box()] }).length, 1);
  // Sixteen at most, the widest footprints first, the list's order at equal size.
  const many = { parts: Array.from({ length: 20 }, (_, i) => box({ at: [i * 2 - 20, 0, 0], size: [1 + (i === 7 ? 1 : 0), 1, 1] })) };
  caps = C.recipeCapsules(many);
  assert.equal(caps.length, 16);
  assert.ok(near((caps[0][0] + caps[0][2]) / 2, -6), 'the widest first');
  assert.ok(near((caps[1][0] + caps[1][2]) / 2, -20), 'then in the order of the list');
  // Under a roof on posts, one passes: the posts only, and the bollard.
  const gate = plain(C.recipeCapsules(C.cleanRecipe(SAMPLE.kinds.portique)));
  assert.equal(gate.length, 2, JSON.stringify(gate));
  assert.deepEqual(gate.map((c) => c[0]).sort((a, b) => a - b), [-3, 3]);
});

test('the file: only the recipes its objects use, read back; the schema takes it', () => {
  const set = C.cleanRecipes(SAMPLE.kinds, false);
  assert.deepEqual(Object.keys(plain(set)).sort(), ['essai_formes', 'portique', 'stupa_blanc']);
  const objs = [{ kind: 'stupa_blanc', lat: 10, lon: 104, heading: 0, size: 1 }, { kind: 'palm_a', lat: 10, lon: 104, heading: 0, size: 1 },
    { kind: 'stupa_blanc', lat: 10.001, lon: 104, heading: 0, size: 1 }];
  const f = plain(C.recipesField(set, objs));
  assert.deepEqual(Object.keys(f.kinds), ['stupa_blanc']);
  assert.equal(f.v, 1);
  assert.ok(C.recipesOk(f));
  assert.equal(C.recipesField(set, [{ kind: 'palm_a' }]), null, 'no object made of a recipe: no field');
  assert.equal(C.recipesField({}, objs), null);
  assert.deepEqual(validateSchema(readSchema().properties.recipes, f), [], 'the schema takes it');
  assert.deepEqual(validateSchema(readSchema().properties.recipes, plain(C.recipesField(set, Object.keys(set).map((k) => ({ kind: k }))))), []);
  const back = plain(C.recipesFromTrack({ recipes: f }));
  assert.deepEqual(back, { stupa_blanc: f.kinds.stupa_blanc });
  assert.deepEqual(plain(C.recipesFromTrack({ recipes: { v: 2, kinds: f.kinds } })), {}, 'another version: ignored');
  assert.deepEqual(plain(C.recipesFromTrack({})), {});
  assert.ok(!C.recipesOk({ v: 1, kinds: {} }));
  assert.ok(!C.recipesOk({ v: 1, kinds: { 'Bad Id': f.kinds.stupa_blanc } }));
  assert.ok(!C.recipesOk({ v: 1, kinds: { a: { name: 'a', parts: [box({ color: '#FFFFFF' })] } } }), 'not as the editor writes it');
  assert.equal(Object.keys(C.cleanRecipes(Object.fromEntries(Array.from({ length: 70 }, (_, i) => ['k' + i, { name: 'k', parts: [box()] }])), true)).length, 64);
});

test('the shared library: the latest wins, written sorted, read back', () => {
  const a = { name: 'A', parts: [box()], updated: '2026-12-01T00:00:00Z' }, b = { name: 'B', parts: [box()], updated: '2026-12-02T00:00:00Z' };
  assert.equal(C.mergeRecipes({ x: a }, { x: b }).x.name, 'B');
  assert.equal(C.mergeRecipes({ x: b }, { x: a }).x.name, 'B');
  assert.equal(C.mergeRecipes({ x: { name: 'old', parts: [box()] } }, { x: a }).x.name, 'A', 'one without a date is the older');
  assert.equal(C.mergeRecipes({ x: a }, { x: Object.assign({}, a, { name: 'same day' }) }).x.name, 'same day', 'the second at equal dates');
  assert.deepEqual(Object.keys(C.mergeRecipes({ x: a }, { y: b })).sort(), ['x', 'y']);
  const text = C.recipesLibraryText({ zeta: C.cleanRecipe(b), alpha: C.cleanRecipe(a) }, '2026-12-03T00:00:00Z');
  assert.ok(text.indexOf('"alpha"') < text.indexOf('"zeta"') && text.endsWith('\n'));
  assert.deepEqual(Object.keys(plain(C.recipesLibraryRead(text))), ['alpha', 'zeta']);
  assert.deepEqual(JSON.parse(text), { v: 1, updated: '2026-12-03T00:00:00Z', kinds: { alpha: plain(C.cleanRecipe(a)), zeta: plain(C.cleanRecipe(b)) } });
  assert.equal(text.split('\n').filter((l) => l.startsWith('   {"t"')).length, 2, 'one part to a line');
  assert.deepEqual(JSON.parse(C.recipesLibraryText({}, 'x')), { v: 1, updated: 'x', kinds: {} });
  assert.deepEqual(plain(C.recipesLibraryRead('not json')), {});
  assert.deepEqual(plain(C.recipesLibraryRead('{"v":2,"kinds":{}}')), {});
});

test('the site\'s shared library (tracks/objects.json): every recipe as the editor writes it', () => {
  const file = new URL('../../tracks/objects.json', TOOL_DIR);
  const text = fs.readFileSync(file, 'utf8'), lib = JSON.parse(text);
  assert.equal(lib.v, 1);
  const kinds = C.recipesLibraryRead(text);
  assert.deepEqual(plain(kinds), lib.kinds, 'nothing of it is left out or rewritten by the editor');
  assert.equal(C.recipesLibraryText(kinds, lib.updated), text, 'written as « Partager » writes it');
  for (const id of Object.keys(lib.kinds)) {
    assert.ok(C.OBJECT_KIND.test(id), id);
    assert.ok(C.recipeCost(kinds[id]) <= C.RECIPE.maxCost, id + ': within the cost');
  }
  // The statue redone as a recipe: the monument's size, its obstacles within the limit.
  const st = kinds.statue_equestre_kampot, b = C.recipeBounds(st);
  assert.ok(st && st.parts.length > 100);
  assert.ok(b.max[1] > 6.5 && b.max[1] < 7.5 && b.max[0] - b.min[0] > 11 && b.max[0] - b.min[0] < 14.5, JSON.stringify(b));
  assert.equal(C.recipeCapsules(st).length, C.RECIPE.maxCaps);
});

test('an identifier for a new recipe: from its name, never one in use', () => {
  assert.equal(C.recipeId('Stupa blanc', new Set()), 'stupa_blanc');
  assert.equal(C.recipeId('Stupa blanc', new Set(['stupa_blanc'])), 'stupa_blanc_2');
  assert.equal(C.recipeId('Stupa blanc', (k) => k === 'stupa_blanc' || k === 'stupa_blanc_2'), 'stupa_blanc_3');
  assert.equal(C.recipeId('ស្តូប', new Set()), 'objet');
  assert.ok(C.OBJECT_KIND.test(C.recipeId('Une très longue appellation de monument qui dépasse la limite des identifiants', new Set())));
});

test('the sample recipes: the editor computes what the game builds (its recipe_check, recorded)', () => {
  const game = readJsonFixture('recipes-sample.game.json').kinds;
  const close = (x, y) => x.length === y.length && x.every((v, i) => Math.abs(v - y[i]) <= 2e-3);
  assert.deepEqual(Object.keys(game).sort(), Object.keys(SAMPLE.kinds).sort());
  for (const id of Object.keys(game)) {
    const r = C.cleanRecipe(SAMPLE.kinds[id]), g = game[id], b = C.recipeBounds(r);
    assert.equal(C.recipeCost(r), g.cost, id + ': cost');
    assert.equal(r.parts.length, g.parts, id + ': parts');
    assert.equal(C.recipeMesh(r).tris, g.tris_real, id + ': triangles');
    assert.equal(r.hit || 'solid', g.hit, id + ': collisions');
    assert.ok(close(plain(b.min), g.min) && close(plain(b.max), g.max), id + ': bounds ' + JSON.stringify(b));
    assert.deepEqual(plain(C.recipePalette(r)), g.pal, id + ': main colours');
    const caps = plain(C.recipeCapsules(r));
    assert.equal(caps.length, g.caps.length, id + ': obstacles');
    caps.forEach((c, i) => {
      const h = g.caps[i];
      assert.ok(close(c, h) || close(c, [h[2], h[3], h[0], h[1], h[4], h[5]]), id + ': obstacle ' + i + ' ' + JSON.stringify(c) + ' / ' + JSON.stringify(h));
    });
    g.each.forEach((e, i) => {
      const p = r.parts[i], pb = C.partBounds(p);
      assert.equal(p.t, e.t);
      assert.equal(C.partCost(p), e.cost, id + ' part ' + i + ': cost');
      assert.equal(C.partTriangles(p).pos.length / 9, e.tris_real, id + ' part ' + i + ': triangles');
      assert.ok(close(plain(pb.min), e.min) && close(plain(pb.max), e.max), id + ' part ' + i + ' (' + p.t + '): bounds ' + JSON.stringify(pb) + ' / ' + JSON.stringify(e));
    });
  }
});

test('a colour as the game holds it: linear on 8 bits, a dark one moves by a shade', () => {
  assert.equal(C.recipeStored('#a03c28'), '#a03d26');
  assert.equal(C.recipeStored('#909090'), '#909090');
  assert.equal(C.recipeStored('#ffffff'), '#ffffff');
  assert.equal(C.recipeStored('#000000'), '#000000');
  assert.equal(C.recipeStored('#c86450'), '#c8634f');
});

test('the sample recipes: what the editor computes of them', () => {
  const out = {};
  for (const id of Object.keys(SAMPLE.kinds)) {
    const r = C.cleanRecipe(SAMPLE.kinds[id]), b = C.recipeBounds(r);
    assert.equal(r.parts.length, SAMPLE.kinds[id].parts.length, id + ': every part of the sample is valid');
    out[id] = { cost: C.recipeCost(r), parts: r.parts.length, caps: C.recipeCapsules(r).length, h: Math.round(b.max[1] * 1000) / 1000 };
  }
  assert.deepEqual(out, { stupa_blanc: { cost: 324, parts: 5, caps: 3, h: 5.8 }, essai_formes: { cost: 624, parts: 10, caps: 7, h: 4 }, portique: { cost: 132, parts: 5, caps: 2, h: 5.6 } });
});
