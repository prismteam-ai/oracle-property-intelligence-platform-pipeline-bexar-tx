// Local CAR of each Parquet part's UnixFS DAG, built exactly as atlas scripts/unixfs.mjs computes the part CID (Kubo add
// --cid-version=1 --raw-leaves: 262,144-byte raw leaves, balanced dag-pb, 174 links per node). Each CAR is rooted at the part
// CID and named <cid>.car; the computed root must equal the CID unixfs.mjs gives the file.
// usage: ATLAS=<atlas clone> node part-cars.mjs <tables dir> <out dir>   -> prints "table<TAB>file<TAB>cid<TAB>blocks"
import { createHash } from 'node:crypto';
import { createWriteStream, mkdirSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { pipeline } from 'node:stream/promises';
import { Readable } from 'node:stream';
const A = process.env.ATLAS;
const { CarWriter } = await import(A + '/node_modules/@ipld/car/src/index.js');
const { CID } = await import(A + '/node_modules/multiformats/dist/src/cid.js');
const { create: digestOf } = await import(A + '/node_modules/multiformats/dist/src/hashes/digest.js');
const varint = await import(A + '/node_modules/multiformats/dist/src/varint.js');
const { unixfsCid, CHUNK_BYTES, LINKS_PER_NODE } = await import(A + '/scripts/unixfs.mjs');
const [dir, out] = process.argv.slice(2); mkdirSync(out, { recursive: true });
const cidOf = (code, b) => CID.createV1(code, digestOf(0x12, createHash('sha256').update(b).digest()));
const uv = (n) => [...varint.encodeTo(n, new Uint8Array(varint.encodingLength(n)))];
const field = (k, b) => [k, ...uv(b.length), ...b];
for (const t of readdirSync(dir).filter((t) => statSync(`${dir}/${t}`).isDirectory())) {
  for (const f of readdirSync(`${dir}/${t}`).filter((f) => f.endsWith('.parquet'))) {
    const bytes = readFileSync(`${dir}/${t}/${f}`); const blocks = [];
    let nodes = [];
    for (let at = 0; at < bytes.length || nodes.length === 0; at += CHUNK_BYTES) {
      const c = bytes.subarray(at, at + CHUNK_BYTES); const cid = cidOf(0x55, c);
      blocks.push({ cid, bytes: c }); nodes.push({ cid, fileBytes: c.length, dagBytes: c.length });
      if (bytes.length === 0) break;
    }
    while (nodes.length > 1) {
      const next = [];
      for (let i = 0; i < nodes.length; i += LINKS_PER_NODE) {
        const ch = nodes.slice(i, i + LINKS_PER_NODE); const fileBytes = ch.reduce((s, c) => s + c.fileBytes, 0);
        const data = [0x08, 2, 0x18, ...uv(fileBytes), ...ch.flatMap((c) => [0x20, ...uv(c.fileBytes)])];
        const links = ch.flatMap((c) => field(0x12, [...field(0x0a, c.cid.bytes), ...field(0x12, []), 0x18, ...uv(c.dagBytes)]));
        const b = Uint8Array.from([...links, ...field(0x0a, data)]); const cid = cidOf(0x70, b);
        blocks.push({ cid, bytes: b }); next.push({ cid, fileBytes, dagBytes: b.length + ch.reduce((s, c) => s + c.dagBytes, 0) });
      }
      nodes = next;
    }
    const root = nodes[0].cid;
    if (root.toString() !== unixfsCid(bytes)) throw new Error(`${t}/${f}: ${root} != unixfs.mjs ${unixfsCid(bytes)}`);
    const { writer, out: o } = CarWriter.create([root]);
    const done = pipeline(Readable.from(o), createWriteStream(`${out}/${root}.car`));
    for (const b of blocks) await writer.put(b);
    await writer.close(); await done;
    console.log(`${t}\t${f}\t${root}\t${blocks.length}`);
  }
}
