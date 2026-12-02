// usage: node tables-list.mjs <tablesCid>  -> prints "name<TAB>i<TAB>partCid" per part (block hash-verified)
import * as dagJson from '@ipld/dag-json';
import * as dagCbor from '@ipld/dag-cbor';
import { CID } from 'multiformats/cid';
import { sha256 } from 'multiformats/hashes/sha2';
const cid = CID.parse(process.argv[2]);
const res = await fetch(`https://ipfs.filebase.io/ipfs/${cid}?format=raw`, { headers: { accept: 'application/vnd.ipld.raw' } });
if (!res.ok) throw new Error(`HTTP ${res.status}`);
const bytes = new Uint8Array(await res.arrayBuffer());
const h = await sha256.digest(bytes);
if (!h.bytes.every((b, i) => b === cid.multihash.bytes[i])) throw new Error('hash mismatch');
const node = cid.code === dagJson.code ? dagJson.decode(bytes) : dagCbor.decode(bytes);
console.error(`label ${node.label} county_root ${node.county_root}`);
for (const [name, t] of Object.entries(node.tables)) for (const [i, p] of (t.parts ?? []).entries()) console.log(`${name}\t${i}\t${p.cid}\t${p.rows ?? ''}`);
