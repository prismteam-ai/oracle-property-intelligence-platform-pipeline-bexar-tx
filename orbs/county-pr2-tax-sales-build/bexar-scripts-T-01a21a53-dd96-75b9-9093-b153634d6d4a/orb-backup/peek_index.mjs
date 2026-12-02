import * as dagCbor from '@ipld/dag-cbor';
import { readFileSync } from 'node:fs';
const b = readFileSync(process.argv[2]);
// index.bin is a CAR section: varint length, CID, block
let i = 0, len = 0, s = 0; for (;;) { const x = b[i++]; len |= (x & 0x7f) << s; s += 7; if (!(x & 0x80)) break; }
const { CID } = await import('multiformats/cid');
const [cid, rest] = CID.decodeFirst(b.subarray(i));
const v = dagCbor.decode(rest.subarray(0, len - cid.bytes.length));
const show = (o, d = 0) => JSON.stringify(o, (k, x) => (x && x['/'] ? x : x?.asCID ? { cid: x.toString() } : x), 0).slice(0, 1500);
console.log(cid.toString(), Object.keys(v), show(v));
