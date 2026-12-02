import * as dagCbor from '@ipld/dag-cbor';
import * as dagJson from '@ipld/dag-json';
import { readFileSync } from 'node:fs';
const b = readFileSync(process.argv[2]);
let v; try { v = dagCbor.decode(b) } catch { v = dagJson.decode(b) }
const s = JSON.stringify(v, (k, x) => (x?.asCID ? '<' + x.toString() + '>' : (x instanceof Uint8Array ? `<bytes ${x.length}>` : x)));
console.log(s.slice(0, +(process.argv[3] ?? 2500)));
