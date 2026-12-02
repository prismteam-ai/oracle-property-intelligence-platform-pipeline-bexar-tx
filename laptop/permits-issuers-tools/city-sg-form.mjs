// Dump the SmartGov advanced-search form HTML around the date fields (approved profile).
import { launch, freshContext } from './profile.mjs';
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
await p.goto(`${process.argv[2]}/ApplicationPublic/ApplicationSearchAdvanced`, { waitUntil: 'domcontentloaded', timeout: 60000 });
const h = await p.evaluate(() => document.querySelector('form')?.outerHTML || document.body.innerHTML);
const i = h.indexOf('SubmittedOn'); console.log(h.slice(Math.max(0, i - 1500), i + 2500));
const s = await p.evaluate(() => [...document.scripts].map(s => s.src || s.text.slice(0, 0)).filter(Boolean)); console.log(s.join('\n'));
await b.close();
