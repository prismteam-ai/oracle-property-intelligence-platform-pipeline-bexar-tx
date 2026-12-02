// Verify a tables CAR: single root == expected, every block hashes to its CID, no duplicates,
// and every block reachable from the root (dag-json root -> part CIDs -> dag-pb links) is present.
// usage: node verify_tables_car.mjs <car> <root>
import { createReadStream } from 'node:fs';
import { createHash } from 'node:crypto';
const imp = (m) => import(m);
const { CarBlockIterator } = await imp('@ipld/car');
const { CID } = await imp('multiformats/cid');
const dagJson = await imp('@ipld/dag-json');
const vr = (b, i) => { let x = 0, s = 0; for (;;) { const c = b[i++]; x += (c & 0x7f) * 2 ** s; s += 7; if (c < 0x80) return [x, i]; } };
const pbLinks = (b) => { const out = []; let i = 0; while (i < b.length) { const [tag, j] = vr(b, i); const [len, k] = vr(b, j); if (tag === 0x12) { let a = k; const end = k + len; while (a < end) { const [t2, a1] = vr(b, a); const [l2, a2] = vr(b, a1); if (t2 === 0x0a) out.push(CID.decode(b.subarray(a2, a2 + l2)).toString()); a = a2 + l2; } } i = k + len; } return out; };
const [file, rootText] = process.argv.slice(2);
const it = await CarBlockIterator.fromIterable(createReadStream(file));
const roots = (await it.getRoots()).map(String);
if (roots.length !== 1 || roots[0] !== rootText) throw new Error(`roots ${roots}`);
const have = new Set(); const links = new Map(); let n = 0, dup = 0, bad = 0;
for await (const { cid, bytes } of it) {
  n++;
  const k = cid.toString();
  if (have.has(k)) dup++;
  have.add(k);
  if (createHash('sha256').update(bytes).digest().compare(Buffer.from(cid.multihash.digest)) !== 0) bad++;
  if (cid.code === 0x0129) {
    const d = dagJson.decode(bytes);
    links.set(k, Object.values(d.tables).flatMap((t) => t.parts.map((p) => CID.asCID(p.cid).toString())));
  } else if (cid.code === 0x70) links.set(k, pbLinks(bytes));
}
const stack = [rootText], seen = new Set(); let missing = 0;
while (stack.length) { const k = stack.pop(); if (seen.has(k)) continue; seen.add(k); if (!have.has(k)) { missing++; continue; } stack.push(...(links.get(k) ?? [])); }
console.log(JSON.stringify({ root: roots[0], blocks: n, duplicates: dup, bad_hash: bad, reachable: seen.size, missing, unreachable: n - dup - (seen.size - missing) }));
