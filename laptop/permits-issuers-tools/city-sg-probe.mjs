// Probe SmartGov advanced search: list Module options and other form fields (approved profile).
import { launch, freshContext } from './profile.mjs';
const base = process.argv[2];
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
const r = await p.goto(`${base}/ApplicationPublic/ApplicationSearchAdvanced`, { waitUntil: 'domcontentloaded', timeout: 60000 });
console.log('status', r.status(), await p.title());
const sel = await p.evaluate(() => [...document.querySelectorAll('select')].map(s => ({ name: s.name, id: s.id, opts: [...s.options].map(o => o.value + '=' + o.text.trim()).slice(0, 80) })));
console.log(JSON.stringify(sel, null, 1));
const inputs = await p.evaluate(() => [...document.querySelectorAll('input')].map(i => i.name + ':' + i.type).filter(x => !x.startsWith(':')));
console.log(inputs.join(' '));
await b.close();
