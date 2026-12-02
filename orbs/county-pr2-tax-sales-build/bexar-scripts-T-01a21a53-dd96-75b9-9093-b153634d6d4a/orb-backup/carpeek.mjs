import { CarReader } from '@ipld/car';
import * as dagJson from '@ipld/dag-json';
import { readFileSync } from 'node:fs';
const r = await CarReader.fromBytes(readFileSync(process.argv[2]));
const [root] = await r.getRoots();
const show = async (c) => { const b = await r.get(c); try { return dagJson.decode(b.bytes); } catch { return `codec ${c.code}`; } };
const idx = await show(root); console.log('root', root.toString(), JSON.stringify(idx).slice(0, 400));
const sh = await show(idx.shards[0]); console.log('shard0', JSON.stringify(sh).slice(0, 500));
