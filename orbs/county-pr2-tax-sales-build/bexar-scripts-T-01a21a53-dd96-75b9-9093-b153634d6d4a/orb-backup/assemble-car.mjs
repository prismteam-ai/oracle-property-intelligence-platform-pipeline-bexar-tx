// Assemble one county CAR from chunk CARs written by `elephant-cli hash --output-car` over contiguous ranges of the
// sorted property ZIP names (the CLI's own order), every chunk but the last holding a multiple of SHARD properties.
// Then every chunk shard is exactly a shard of the whole archive, and the CLI layout (per shard: its properties'
// blocks, then the shard block; the CountyIndex last) is reproduced by copying each chunk CAR's blocks except its
// own CountyIndex and appending the CountyIndex over all shards: byte-identical to a single `hash` run.
// Checks: each chunk's root is the index rebuilt from its CSV; each non-last chunk is a multiple of SHARD; every
// chunk's CountyIndex is its last block. --consume deletes each chunk CAR once copied.
// usage: node assemble-car.mjs <out.car> <shard size> [--consume] <chunk1.car> <chunk1.csv> [<chunk2.car> <chunk2.csv> ...]
import { createReadStream, createWriteStream, renameSync, statSync, unlinkSync } from 'node:fs';
import { createInterface } from 'node:readline';
import { CarBlockIterator, CarWriter } from '@ipld/car';
import * as dagJson from '@ipld/dag-json';
import { CID } from 'multiformats/cid';
import { sha256 } from 'multiformats/hashes/sha2';

const args = process.argv.slice(2);
const consume = args.includes('--consume');
const [out, shardText, ...rest] = args.filter((a) => a !== '--consume');
const SHARD = Number(shardText);
const chunks = [];
for (let i = 0; i < rest.length; i += 2) chunks.push({ car: rest[i], csv: rest[i + 1] });

const block = async (value) => {
  const bytes = dagJson.encode(value);
  return { cid: CID.createV1(dagJson.code, await sha256.digest(bytes)), bytes };
};
async function entriesOf(csvPath) {
  const order = [], by = new Map();
  let header = true;
  for await (const line of createInterface({ input: createReadStream(csvPath) })) {
    if (header) { header = false; continue; }
    if (!line) continue;
    const [p, g, d] = line.split(',');
    if (!by.has(p)) { by.set(p, {}); order.push(p); }
    by.get(p)[g] = CID.parse(d);
  }
  return order.map((p) => ({ data_groups: by.get(p), property_cid: CID.parse(p) }));
}
async function indexOf(entries) {
  const shards = [];
  for (let i = 0; i < entries.length; i += SHARD) shards.push(await block({ properties: entries.slice(i, i + SHARD) }));
  return { root: await block({ label: 'CountyIndex', properties: entries.length, shards: shards.map((s) => s.cid), version: 1 }), shards };
}

const all = [];
for (const [n, c] of chunks.entries()) {
  const e = await entriesOf(c.csv);
  if (n < chunks.length - 1 && e.length % SHARD) throw new Error(`${c.csv}: ${e.length} properties, not a multiple of ${SHARD}`);
  const it = await CarBlockIterator.fromIterable(createReadStream(c.car));
  const r = (await it.getRoots())[0].toString();
  c.root = r;
  const own = await indexOf(e);
  if (own.root.cid.toString() !== r) throw new Error(`${c.car}: rebuilt chunk index ${own.root.cid} != its root ${r}`);
  all.push(...e);
}
const idx = await indexOf(all);
const { writer, out: stream } = CarWriter.create([idx.root.cid]);
const tmp = out + '.tmp';
const ws = createWriteStream(tmp);
const done = (async () => {
  for await (const b of stream) if (!ws.write(b)) await new Promise((r) => ws.once('drain', r));
  ws.end();
  await new Promise((r) => ws.on('finish', r));
})();
let blocks = 0;
for (const c of chunks) {
  const it = await CarBlockIterator.fromIterable(createReadStream(c.car));
  let last = null;
  for await (const b of it) {
    if (last) { await writer.put(last); blocks++; }
    last = b;
  }
  if (!last || last.cid.toString() !== c.root) throw new Error(`${c.car}: its CountyIndex is not its last block`);
  if (consume) unlinkSync(c.car);
}
await writer.put(idx.root); blocks++;
await writer.close();
await done;
renameSync(tmp, out);
console.log(JSON.stringify({ root: idx.root.cid.toString(), properties: all.length, shards: idx.shards.length, blocks, bytes: statSync(out).size }));
