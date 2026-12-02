// One new dag-json block linking to #197's shard 0 (pinned in the account's elephant-atlas bucket), written as a
// one-block CAR: does Filebase pin it recursively from an import=car upload that lacks the linked blocks?
import * as dagJson from '@ipld/dag-json';
import { CID } from 'multiformats/cid';
import { sha256 } from 'multiformats/hashes/sha2';
import { CarWriter } from '@ipld/car';
import { writeFileSync } from 'node:fs';
const shard = CID.parse(process.argv[2]);
const bytes = dagJson.encode({ label: 'atlas-pin-test', at: process.argv[3], link: shard });
const cid = CID.create(1, dagJson.code, await sha256.digest(bytes));
const { writer, out } = CarWriter.create([cid]);
const chunks = []; const done = (async () => { for await (const c of out) chunks.push(c) })();
await writer.put({ cid, bytes }); await writer.close(); await done;
writeFileSync(process.argv[4], Buffer.concat(chunks)); console.log(cid.toString());
