// usage (from ~/code/atlas): node dag-readback.mjs <archiveRoot> — hashed readback: root, first+last shard, first+last property each, their data-group blocks
import * as dagJson from '@ipld/dag-json'; import * as dagCbor from '@ipld/dag-cbor';
import { CID } from 'multiformats/cid'; import { sha256 } from 'multiformats/hashes/sha2';
const get = async (c) => { const cid = CID.parse(String(c)); const r = await fetch(`https://ipfs.filebase.io/ipfs/${cid}?format=raw`, { headers: { accept: 'application/vnd.ipld.raw' } });
  if (!r.ok) throw new Error(`${cid} HTTP ${r.status}`); const b = new Uint8Array(await r.arrayBuffer());
  const h = await sha256.digest(b); if (!h.bytes.every((x, i) => x === cid.multihash.bytes[i])) throw new Error(`${cid} hash mismatch`);
  return cid.code === dagJson.code ? dagJson.decode(b) : cid.code === dagCbor.code ? dagCbor.decode(b) : b; };
const links = (o, out = []) => { if (o && typeof o === 'object') { const c = CID.asCID(o); if (c) out.push(c); else for (const v of Object.values(o)) links(v, out); } return out; };
const root = await get(process.argv[2]); const shards = links(root); let n = 1;
for (const s of [shards[0], shards.at(-1)]) { const l = links(await get(s)); n++;
  for (const p of [l[0], l.at(-1)]) { const pl = links(await get(p)); n++; for (const g of pl) { await get(g); n++; } } }
console.log(`archive readback ok: ${root.label}, ${shards.length} shards, ${n} blocks hashed`);
