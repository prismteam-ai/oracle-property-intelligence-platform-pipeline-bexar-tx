// usage (from ~/code/atlas): node .fetch-part.mjs <cid> <out>  -> downloads via Filebase gateway, checks unixfsCid == cid
import { unixfsCid } from './scripts/unixfs.mjs';
import { CID } from 'multiformats/cid';
import fs from 'node:fs';
const [cid, out] = process.argv.slice(2);
let bytes;
for (let i = 0; i < 4; i++) {
  const r = await fetch(`https://ipfs.filebase.io/ipfs/${cid}`);
  if (r.ok) { bytes = new Uint8Array(await r.arrayBuffer()); break; }
  console.error(`HTTP ${r.status}, retry`); await new Promise(s => setTimeout(s, 3000 * (i + 1)));
}
const got = (await unixfsCid(bytes)).toString();
if (CID.parse(got).toV1().toString() !== CID.parse(cid).toV1().toString()) { console.error(`CID mismatch ${got}`); process.exit(1); }
fs.writeFileSync(out + '.tmp', bytes); fs.renameSync(out + '.tmp', out);
console.log(`${out} ${bytes.length} OK`);
