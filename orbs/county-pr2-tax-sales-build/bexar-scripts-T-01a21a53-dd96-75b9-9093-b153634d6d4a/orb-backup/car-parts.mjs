// The county CAR as S3 multipart parts, never whole on disk. The bytes are exactly assemble-car.mjs's output:
//   header(root) | chunk 0 blocks | chunk 1 blocks | ... | CountyIndex
// where "chunk k blocks" is chunk k's CAR (`hash --output-car` over a contiguous range of the sorted ZIP names, every
// chunk but the last a multiple of SHARD) without its header and without its last block (its own CountyIndex).
//   node car-parts.mjs body <chunk.car> <root>
//       checks the header root is <root> and the last block is <root>; prints {start, end, blocks} (the byte range of
//       the chunk's blocks without its CountyIndex)
//   node car-parts.mjs index <shard> <header.out> <index.out> <csv0> <root0> [<csv1> <root1> ...]
//       rebuilds each chunk's CountyIndex from its CSV and checks it is that chunk's root (and each non-last chunk is a
//       multiple of SHARD); writes the county CAR header (root = CountyIndex over all chunks) and the CountyIndex
//       section, byte for byte as CarWriter writes them; prints {root, properties, shards}
import { createReadStream, writeFileSync } from 'node:fs';
import { createInterface } from 'node:readline';
import { CarIndexer, CarWriter } from '@ipld/car';
import * as dagJson from '@ipld/dag-json';
import { CID } from 'multiformats/cid';
import { sha256 } from 'multiformats/hashes/sha2';

const [cmd, ...a] = process.argv.slice(2);

if (cmd === 'body') {
  const [car, root] = a;
  const ix = await CarIndexer.fromIterable(createReadStream(car));
  const roots = (await ix.getRoots()).map(String);
  if (roots.length !== 1 || roots[0] !== root) throw new Error(`${car}: roots ${roots} != ${root}`);
  let start = null, last = null, blocks = 0;
  for await (const b of ix) {
    if (start === null) start = b.offset;
    last = b; blocks++;
  }
  if (!last || last.cid.toString() !== root) throw new Error(`${car}: its CountyIndex is not its last block`);
  console.log(JSON.stringify({ start, end: last.offset, blocks: blocks - 1 }));
} else if (cmd === 'index') {
  const [shardText, headerOut, indexOut, ...rest] = a;
  const SHARD = Number(shardText);
  const block = async (value) => {
    const bytes = dagJson.encode(value);
    return { cid: CID.createV1(dagJson.code, await sha256.digest(bytes)), bytes };
  };
  const entriesOf = async (csvPath) => {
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
  };
  const indexOf = async (entries) => {
    const shards = [];
    for (let i = 0; i < entries.length; i += SHARD) shards.push(await block({ properties: entries.slice(i, i + SHARD) }));
    return { root: await block({ label: 'CountyIndex', properties: entries.length, shards: shards.map((s) => s.cid), version: 1 }), shards };
  };
  const all = [];
  for (let i = 0; i < rest.length; i += 2) {
    const e = await entriesOf(rest[i]);
    if (i + 2 < rest.length && e.length % SHARD) throw new Error(`${rest[i]}: ${e.length} properties, not a multiple of ${SHARD}`);
    const own = await indexOf(e);
    if (own.root.cid.toString() !== rest[i + 1]) throw new Error(`${rest[i]}: rebuilt chunk index ${own.root.cid} != its root ${rest[i + 1]}`);
    all.push(...e);
  }
  const idx = await indexOf(all);
  const { writer, out } = CarWriter.create([idx.root.cid]);
  const parts = [];
  const done = (async () => { for await (const b of out) parts.push(b); })();
  await writer.put(idx.root);
  await writer.close();
  await done;
  const buf = Buffer.concat(parts);
  const ix = await CarIndexer.fromBytes(buf);
  let first = null;
  for await (const b of ix) first ??= b;
  writeFileSync(headerOut, buf.subarray(0, first.offset));
  writeFileSync(indexOut, buf.subarray(first.offset));
  console.log(JSON.stringify({ root: idx.root.cid.toString(), properties: all.length, shards: idx.shards.length }));
} else {
  throw new Error('usage: car-parts.mjs body|index ...');
}
