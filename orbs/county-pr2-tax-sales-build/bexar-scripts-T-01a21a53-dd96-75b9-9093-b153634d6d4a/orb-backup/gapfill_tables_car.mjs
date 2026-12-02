// Gap fill step 5: the new CountyTables block and an incremental tables CAR (new block + UnixFS DAGs of the new
// parts only; #197's unchanged parts are reused by CID and are already pinned). UnixFS rules as tables-car.mjs
// (262,144-byte raw leaves, balanced dag-pb, 174 links per node).
// usage: node gapfill_tables_car.mjs <#197 tables block bytes> <#197 tables root> <plan.json> <out.car>
import { createHash } from 'node:crypto';
import { createWriteStream, readFileSync, statSync } from 'node:fs';

const imp = (m) => import(m);
const { CarWriter } = await imp('@ipld/car');
const { varint } = await imp('multiformats');
const { CID } = await imp('multiformats/cid');
const { create: digestOf } = await imp('multiformats/hashes/digest');
const dagJson = await imp('@ipld/dag-json');

const [blkPath, oldRoot, planPath, out] = process.argv.slice(2);
const CHUNK = 262_144, LINKS = 174, RAW = 0x55, DAG_PB = 0x70, DAG_JSON = 0x0129, SHA256 = 0x12;
const cidOf = (code, bytes) => CID.createV1(code, digestOf(SHA256, createHash('sha256').update(bytes).digest()));
const uv = (n) => [...varint.encodeTo(n, new Uint8Array(varint.encodingLength(n)))];
const field = (key, bytes) => [key, ...uv(bytes.length), ...bytes];

const oldBytes = readFileSync(blkPath);
if (cidOf(DAG_JSON, oldBytes).toString() !== oldRoot) throw new Error('old tables block does not hash to its root');
const block = dagJson.decode(oldBytes);
const plan = JSON.parse(readFileSync(planPath, 'utf8'));

const blocks = [];
function unixfs(bytes) {
  let nodes = [];
  for (let at = 0; at < bytes.length || at === 0; at += CHUNK) {
    const chunk = bytes.subarray(at, at + CHUNK);
    const cid = cidOf(RAW, chunk);
    blocks.push({ cid, bytes: chunk });
    nodes.push({ cid, fileBytes: chunk.length, dagBytes: chunk.length });
  }
  while (nodes.length > 1) {
    const next = [];
    for (let i = 0; i < nodes.length; i += LINKS) {
      const ch = nodes.slice(i, i + LINKS);
      const fileBytes = ch.reduce((s, c) => s + c.fileBytes, 0);
      const data = [0x08, 2, 0x18, ...uv(fileBytes), ...ch.flatMap((c) => [0x20, ...uv(c.fileBytes)])];
      const links = ch.flatMap((c) => field(0x12, [...field(0x0a, c.cid.bytes), ...field(0x12, []), 0x18, ...uv(c.dagBytes)]));
      const b = Uint8Array.from([...links, ...field(0x0a, data)]);
      const cid = cidOf(DAG_PB, b);
      blocks.push({ cid, bytes: b });
      next.push({ cid, fileBytes, dagBytes: b.length + ch.reduce((s, c) => s + c.dagBytes, 0) });
    }
    nodes = next;
  }
  return nodes[0].cid;
}

const pq = async (f) => { // row count from the Parquet footer is in plan; bytes and CID here
  const bytes = readFileSync(f);
  return { bytes: bytes.length, cid: unixfs(bytes) };
};
let newParts = 0;
for (const [name, t] of Object.entries(block.tables)) {
  const p = plan.tables[name];
  if (!p) throw new Error(`plan lacks ${name}`);
  if (p.replace.length) {
    if (t.parts.length !== 1 || p.replace.length !== 1) throw new Error(`${name}: replace expects one part`);
    const x = await pq(p.replace[0]);
    t.parts = [{ bytes: x.bytes, cid: x.cid, rows: p.rows }]; newParts++;
  }
  for (const f of p.append) {
    const x = await pq(f);
    t.parts.push({ bytes: x.bytes, cid: x.cid, rows: p.new_rows }); newParts++;
  }
  t.rows = p.rows;
  if (t.parts.reduce((s, q) => s + q.rows, 0) !== t.rows) throw new Error(`${name}: part rows != table rows`);
}
block.county_root = CID.parse(plan.county_root);
const nb = dagJson.encode(block);
const root = cidOf(DAG_JSON, nb);
const { writer, out: stream } = CarWriter.create([root]);
const w = createWriteStream(out);
const done = (async () => { for await (const c of stream) if (!w.write(c)) await new Promise((r) => w.once('drain', r)); w.end(); await new Promise((r) => w.on('finish', r)); })();
await writer.put({ cid: root, bytes: nb });
for (const b of blocks) await writer.put(b);
await writer.close();
await done;
console.log(JSON.stringify({ tables_root: root.toString(), county_root: plan.county_root, new_parts: newParts,
  blocks: blocks.length + 1, car_bytes: statSync(out).size,
  parts_total: Object.values(block.tables).reduce((s, t) => s + t.parts.length, 0) }));
