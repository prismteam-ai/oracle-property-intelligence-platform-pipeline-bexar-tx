// Complete tables CAR for an Atlas group (what Filebase's import=car needs, as transfer-roots.mjs builds it in CI): rooted at
// the tables block; holds tables.car's blocks, each Parquet part's DAG (CAR exports fetched by CID) and every archive block.
// Checks: every block hashes to its CID; every link of every block is in the CAR; each part's DAG re-assembles to the local
// Parquet file byte for byte. usage:
//   ATLAS=<atlas clone> node full-tables-car.mjs <tables root> <tables dir> <archive.car> <part-car dir> <out.car>
import { createReadStream, createWriteStream, readFileSync, readdirSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { pipeline } from 'node:stream/promises';
import { Readable } from 'node:stream';
const A = process.env.ATLAS + '/node_modules';
const { CarBlockIterator, CarWriter } = await import(A + '/@ipld/car/src/index.js');
const { CID } = await import(A + '/multiformats/dist/src/cid.js');
const { sha256 } = await import(A + '/multiformats/dist/src/hashes/sha2.js');
const dagJson = await import(A + '/@ipld/dag-json/src/index.js');
const [rootS, tablesDir, archiveCar, partDir, outFile] = process.argv.slice(2);
const root = CID.parse(rootS);
const RAW = 0x55, PB = 0x70, DJ = 0x0129;

function varint(b, i) { let x = 0, s = 0, c; do { c = b[i++]; x += (c & 0x7f) * 2 ** s; s += 7; } while (c & 0x80); return [x, i]; }
/** dag-pb links in order: PBNode field 2 = PBLink, PBLink field 1 = Hash. */
function pbLinks(bytes) {
  const out = []; let i = 0;
  while (i < bytes.length) {
    let k; [k, i] = varint(bytes, i); const f = k >> 3, w = k & 7;
    if (w !== 2) throw new Error('unexpected dag-pb wire type ' + w);
    let n; [n, i] = varint(bytes, i); const sub = bytes.subarray(i, i + n); i += n;
    if (f === 2) {
      let j = 0;
      while (j < sub.length) { let k2; [k2, j] = varint(sub, j); const w2 = k2 & 7;
        if (w2 === 2) { let m; [m, j] = varint(sub, j); if ((k2 >> 3) === 1) out.push(CID.decode(sub.subarray(j, j + m))); j += m; }
        else if (w2 === 0) { [, j] = varint(sub, j); } else throw new Error('dag-pb link wire ' + w2); }
    }
  }
  return out;
}
function jsonLinks(v, out = []) {
  const c = CID.asCID(v); if (c) { out.push(c); return out; }
  if (Array.isArray(v)) v.forEach((x) => jsonLinks(x, out)); else if (v && typeof v === 'object') Object.values(v).forEach((x) => jsonLinks(x, out));
  return out;
}
const linksOf = (cid, bytes) => cid.code === RAW ? [] : cid.code === PB ? pbLinks(bytes) : cid.code === DJ ? jsonLinks(dagJson.decode(bytes)) : (() => { throw new Error('codec ' + cid.code); })();

const present = new Set(), wanted = new Set(); let written = 0, bytesOut = 0;
const { writer, out } = CarWriter.create([root]);
const done = pipeline(Readable.from(out), createWriteStream(outFile));
async function add(file, label) {
  let n = 0;
  for await (const { cid, bytes } of await CarBlockIterator.fromIterable(createReadStream(file))) {
    const d = await sha256.digest(bytes);
    if (Buffer.compare(Buffer.from(d.digest), Buffer.from(cid.multihash.digest)) !== 0) throw new Error(`${label}: block ${cid} does not hash to its CID`);
    const k = cid.toString(); if (present.has(k)) continue;
    present.add(k); for (const l of linksOf(cid, bytes)) wanted.add(l.toString());
    await writer.put({ cid, bytes }); n++; written++; bytesOut += bytes.length;
  }
  console.log(`${label}: ${n} new blocks`);
}
await add(`${tablesDir}/tables.car`, 'tables.car');
for (const f of readdirSync(partDir).filter((f) => f.endsWith('.car'))) await add(`${partDir}/${f}`, `part ${f}`);
await add(archiveCar, 'archive');
await writer.close(); await done;
const missing = [...wanted].filter((k) => !present.has(k));
console.log(`written ${written} blocks, ${bytesOut} block bytes; root present ${present.has(root.toString())}; missing links ${missing.length}`);
if (missing.length || !present.has(root.toString())) { console.error('INCOMPLETE', missing.slice(0, 10)); process.exit(1); }

// each part: re-assemble the file from its own CAR and compare with the local Parquet file
const tablesBlocks = new Map();
for await (const { cid, bytes } of await CarBlockIterator.fromIterable(createReadStream(`${tablesDir}/tables.car`))) tablesBlocks.set(cid.toString(), bytes);
const tnode = dagJson.decode(tablesBlocks.get(root.toString()));
let ok = 0;
for (const [name, t] of Object.entries(tnode.tables)) {
  for (const [i, p] of (t.parts ?? []).entries()) {
    const blocks = new Map();
    for await (const { cid, bytes } of await CarBlockIterator.fromIterable(createReadStream(`${partDir}/${p.cid}.car`))) blocks.set(cid.toString(), [cid, bytes]);
    const h = createHash('sha256');
    const walk = (c) => { const [cid, bytes] = blocks.get(c.toString()); if (cid.code === RAW) h.update(bytes); else for (const l of pbLinks(bytes)) walk(l); };
    walk(p.cid);
    const local = createHash('sha256').update(readFileSync(`${tablesDir}/${name}/part-${String(i).padStart(5, '0')}.parquet`)).digest('hex');
    const got = h.digest('hex');
    console.log(`part ${name}/${i} ${p.cid}: ${got === local ? 'byte-equal' : 'DIFFERENT'} to the local file`);
    if (got === local) ok++; else process.exitCode = 1;
  }
}
console.log(`COMPLETE tables CAR ${outFile}: ${ok} parts byte-equal`);
