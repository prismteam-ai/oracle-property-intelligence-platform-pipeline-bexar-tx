// Run Atlas's #223 gate (verify-roots verifyGroup, requireLatest: true, given manifest) on LOCAL files: the gateway fetch serves
// the archive CAR for the page's `car` path, schema blocks from the schema cache, and table blocks from tables.car, so every
// check (CLI validate, CountyIndex shape, data_groups keys = {schema, Seed}, Seed = property cid, embedded labels, schema
// block, CountyTables root + every part by CID) runs as in CI.
// usage: ATLAS=<atlas clone> node gate223-local.mjs <car> <root> <schema> <tables root> <tables.car> <schema cache dir> <manifest.json>
import { createReadStream, existsSync, readFileSync, statSync } from 'node:fs';
import { Readable } from 'node:stream';
const [car, cid, schema, tables, tablesCar, cache, manifestFile] = process.argv.slice(2);
const { CarBlockIterator } = await import(process.env.ATLAS + '/node_modules/@ipld/car/src/index.js');
const { verifyGroup } = await import(process.env.ATLAS + '/scripts/verify-roots.mjs');
const blocks = new Map();
for await (const b of await CarBlockIterator.fromIterable(createReadStream(tablesCar))) blocks.set(b.cid.toString(), b.bytes);
let served = 0;
const fetch = async (url) => {
  const path = url.split('/ipfs/')[1];
  if (path === 'local.car') return new Response(Readable.toWeb(createReadStream(car)), { status: 200, headers: { 'content-length': String(statSync(car).size) } });
  const c = path.split('?')[0];
  const bytes = blocks.get(c) ?? (existsSync(`${cache}/${c}.json`) ? readFileSync(`${cache}/${c}.json`) : null);
  if (!bytes) return new Response('not found', { status: 404 });
  served++;
  return new Response(bytes, { status: 200 });
};
const manifest = JSON.parse(readFileSync(manifestFile, 'utf8'));
try {
  await verifyGroup({ cid, schema, tables, car: 'local.car', key: 'property_improvement' },
    { manifest, requireLatest: true, fetch, gateways: ['http://local'], parallel: 1, deadlineMs: 5_000 });
  console.log(`GATE223 OK (${served} blocks served by CID)`);
} catch (e) { console.error('GATE223 FAIL', e.message); process.exit(1); }
