// Build one CARv1 rooted at the County tables root: the blocks of <tables>/tables.car plus every
// Parquet part as the UnixFS DAG Kubo makes with `add --cid-version=1 --raw-leaves` (262,144-byte
// raw leaves, balanced dag-pb, 174 links per node; same rules as atlas scripts/unixfs.mjs).
// Refuses to write the CAR unless its root is the expected tables root and every part's computed
// CID equals the CID the tables root lists for it.
//   node tables-car.mjs <tables-dir> <expected-root> <out.car>
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const A = '/home/user/code/atlas/node_modules/';
const imp = (p) => import(pathToFileURL(A + p).href);
const { CarReader, CarWriter } = await imp('@ipld/car/src/index.js');
const { CID } = await imp('multiformats/dist/src/cid.js');
const { varint } = await imp('multiformats/dist/src/index.js');
const raw = await imp('multiformats/dist/src/codecs/raw.js');
const { create: digestOf } = await imp('multiformats/dist/src/hashes/digest.js');
const dagJson = await imp('@ipld/dag-json/src/index.js');

const [dir, expect, out] = process.argv.slice(2);
const CHUNK = 262_144, LINKS = 174, DAG_PB = 0x70;
const cidOf = (code, bytes) => CID.createV1(code, digestOf(0x12, createHash('sha256').update(bytes).digest()));
const uv = (n) => [...varint.encodeTo(n, new Uint8Array(varint.encodingLength(n)))];
const field = (k, b) => [k, ...uv(b.length), ...b];

const small = await CarReader.fromBytes(fs.readFileSync(path.join(dir, 'tables.car')));
const roots = await small.getRoots();
if (roots.length !== 1 || roots[0].toString() !== expect) throw new Error(`tables.car root ${roots} != ${expect}`);
const smallBlocks = []; for await (const b of small.blocks()) smallBlocks.push(b);
const rootBlock = smallBlocks.find((b) => b.cid.equals(roots[0]));
const idx = dagJson.decode(rootBlock.bytes);

const { writer, out: carOut } = CarWriter.create([roots[0]]);
const sink = fs.createWriteStream(out + '.tmp');
const piping = (async () => { for await (const c of carOut) if (!sink.write(c)) await new Promise((r) => sink.once('drain', r)); sink.end(); await new Promise((r) => sink.once('finish', r)); })();
for (const b of smallBlocks) await writer.put(b);

let parts = 0, bytes = 0;
for (const [name, t] of Object.entries(idx.tables)) {
  const files = fs.readdirSync(path.join(dir, name)).filter((f) => f.endsWith('.parquet')).sort();
  if (files.length !== t.parts.length) throw new Error(`${name}: ${files.length} files, ${t.parts.length} parts`);
  for (const [i, p] of t.parts.entries()) {
    const f = path.join(dir, name, files[i]);
    const fd = fs.openSync(f, 'r'); const size = fs.fstatSync(fd).size;
    if (size !== p.bytes) throw new Error(`${f}: ${size} bytes, index says ${p.bytes}`);
    let nodes = []; const buf = Buffer.alloc(CHUNK);
    for (let at = 0; at < size || at === 0; at += CHUNK) {
      const n = fs.readSync(fd, buf, 0, CHUNK, at); const chunk = Uint8Array.from(buf.subarray(0, n));
      const cid = cidOf(raw.code, chunk); await writer.put({ cid, bytes: chunk });
      nodes.push({ cid, fileBytes: n, dagBytes: n });
      if (size === 0) break;
    }
    fs.closeSync(fd);
    while (nodes.length > 1) {
      const next = [];
      for (let k = 0; k < nodes.length; k += LINKS) {
        const ch = nodes.slice(k, k + LINKS); const fb = ch.reduce((s, c) => s + c.fileBytes, 0);
        const data = [0x08, 2, 0x18, ...uv(fb), ...ch.flatMap((c) => [0x20, ...uv(c.fileBytes)])];
        const links = ch.flatMap((c) => field(0x12, [...field(0x0a, c.cid.bytes), ...field(0x12, []), 0x18, ...uv(c.dagBytes)]));
        const block = Uint8Array.from([...links, ...field(0x0a, data)]); const cid = cidOf(DAG_PB, block);
        await writer.put({ cid, bytes: block });
        next.push({ cid, fileBytes: fb, dagBytes: block.length + ch.reduce((s, c) => s + c.dagBytes, 0) });
      }
      nodes = next;
    }
    const got = nodes[0].cid.toString(), want = (CID.asCID(p.cid) ?? CID.parse(p.cid['/'])).toString();
    if (got !== want) throw new Error(`${f}: computed ${got}, index says ${want}`);
    parts++; bytes += size;
  }
}
await writer.close(); await piping;
fs.renameSync(out + '.tmp', out);
console.log(JSON.stringify({ root: roots[0].toString(), tables: Object.keys(idx.tables).length, parts, part_bytes: bytes, car_bytes: fs.statSync(out).size }));
