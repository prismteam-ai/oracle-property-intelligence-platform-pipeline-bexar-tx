// Build the full tables CAR for an import=car upload: the CountyTables root block from export-tables' tables.car
// plus every Parquet part as the UnixFS DAG Kubo builds under `add --cid-version=1 --raw-leaves` (Atlas
// scripts/unixfs.mjs rules: 262,144-byte raw leaves, balanced dag-pb tree, at most 174 links per node).
// Stops when tables.car's root is not the expected root, a part's size differs, or a computed part CID differs.
// usage: node tables-car.mjs <export-tables dir> <tables root> <out.car>
import { createHash } from 'node:crypto';
import { createWriteStream, readFileSync, readdirSync, renameSync, statSync, unlinkSync } from 'node:fs';
import { join } from 'node:path';

const imp = (m) => import(m); // node_modules -> ~/atlas/node_modules (symlink next to this script)
const { CarReader, CarWriter } = await imp('@ipld/car');
const { varint } = await imp('multiformats');
const { CID } = await imp('multiformats/cid');
const { create: digestOf } = await imp('multiformats/hashes/digest');
const dagJson = await imp('@ipld/dag-json');

const consume = process.argv.includes('--consume'); // delete each Parquet part once its blocks are written (disk)
const [dir, rootText, out] = process.argv.slice(2).filter((a) => a !== '--consume');
const CHUNK = 262_144, LINKS = 174, RAW = 0x55, DAG_PB = 0x70, SHA256 = 0x12;
const cidOf = (code, bytes) => CID.createV1(code, digestOf(SHA256, createHash('sha256').update(bytes).digest()));
const uv = (n) => [...varint.encodeTo(n, new Uint8Array(varint.encodingLength(n)))];
const field = (key, bytes) => [key, ...uv(bytes.length), ...bytes];

const reader = await CarReader.fromBytes(readFileSync(join(dir, 'tables.car')));
const roots = (await reader.getRoots()).map(String);
if (roots.length !== 1 || roots[0] !== rootText) throw new Error(`tables.car roots ${roots} != ${rootText}`);
const root = CID.parse(rootText);
const { writer, out: stream } = CarWriter.create([root]);
const tmp = out + '.tmp';
const done = new Promise((res, rej) => { const w = createWriteStream(tmp); w.on('finish', res); w.on('error', rej); (async () => { for await (const c of stream) if (!w.write(c)) await new Promise((r) => w.once('drain', r)); w.end(); })().catch(rej); });
let blocks = 0;
const put = async (cid, bytes) => { await writer.put({ cid, bytes }); blocks++; };
for await (const b of reader.blocks()) await put(b.cid, b.bytes);
const index = dagJson.decode((await reader.get(root)).bytes);

let parts = 0, partBytes = 0;
for (const [name, t] of Object.entries(index.tables)) {
  const files = readdirSync(join(dir, name)).filter((f) => f.endsWith('.parquet')).sort();
  if (files.length !== t.parts.length) throw new Error(`${name}: ${files.length} files, index lists ${t.parts.length} parts`);
  for (const [k, p] of t.parts.entries()) {
    const file = join(dir, name, files[k]);
    const bytes = readFileSync(file);
    if (bytes.length !== p.bytes) throw new Error(`${file}: ${bytes.length} bytes, index says ${p.bytes}`);
    let nodes = [];
    for (let at = 0; at < bytes.length || at === 0; at += CHUNK) {
      const chunk = bytes.subarray(at, at + CHUNK);
      const cid = cidOf(RAW, chunk);
      await put(cid, chunk);
      nodes.push({ cid, fileBytes: chunk.length, dagBytes: chunk.length });
    }
    while (nodes.length > 1) {
      const next = [];
      for (let i = 0; i < nodes.length; i += LINKS) {
        const ch = nodes.slice(i, i + LINKS);
        const fileBytes = ch.reduce((s, c) => s + c.fileBytes, 0);
        const data = [0x08, 2, 0x18, ...uv(fileBytes), ...ch.flatMap((c) => [0x20, ...uv(c.fileBytes)])];
        const links = ch.flatMap((c) => field(0x12, [...field(0x0a, c.cid.bytes), ...field(0x12, []), 0x18, ...uv(c.dagBytes)]));
        const block = Uint8Array.from([...links, ...field(0x0a, data)]);
        const cid = cidOf(DAG_PB, block);
        await put(cid, block);
        next.push({ cid, fileBytes, dagBytes: block.length + ch.reduce((s, c) => s + c.dagBytes, 0) });
      }
      nodes = next;
    }
    const want = (CID.asCID(p.cid) ?? CID.parse(p.cid['/'])).toString();
    if (nodes[0].cid.toString() !== want) throw new Error(`${file}: built ${nodes[0].cid}, index says ${want}`);
    parts++; partBytes += bytes.length;
    if (consume) unlinkSync(file);
  }
}
await writer.close();
await done;
renameSync(tmp, out);
console.log(JSON.stringify({ tables: Object.keys(index.tables).length, parts, part_bytes: partBytes, blocks, car_bytes: statSync(out).size }));
