// The OpenStreetMap plan's images: from the relay on the computer for a page read
// from the disk (tile.openstreetmap.org refuses those), from OpenStreetMap otherwise.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { loadCore, TOOL_DIR } from './helpers.mjs';

const C = loadCore();

test('the plan\'s images: the relay for a page read from the disk, OpenStreetMap otherwise', () => {
  assert.equal(C.osmTiles('file:'), 'http://127.0.0.1:47815/osm/{z}/{x}/{y}.png');
  assert.equal(C.osmTiles('https:'), 'https://tile.openstreetmap.org/{z}/{x}/{y}.png');
  assert.equal(C.osmTiles('http:'), C.OSM_TILES);
});

test('the relay listens where the page looks for it, and the launcher installs and starts it', () => {
  const relay = fs.readFileSync(new URL('tuiles-osm.py', TOOL_DIR), 'utf8');
  const port = Number(/^PORT = (\d+)$/m.exec(relay)[1]);
  assert.equal(new URL(C.OSM_RELAY.replace(/\{[xyz]\}/g, '0')).port, String(port));
  assert.match(relay, /\("127\.0\.0\.1", args\.port\)/, 'on this computer only');
  const sh = fs.readFileSync(new URL('editeur-circuits.sh', TOOL_DIR), 'utf8');
  assert.match(sh, /cp "\$HERE\/tuiles-osm\.py" "\$APP\/tuiles-osm\.py"/);
  assert.match(sh, new RegExp('127\\.0\\.0\\.1:' + port + '/ping'));
});
