// SmartGov advanced search (range value: preset 1D/7D/30D/90D/CM/PM/CY/PY) with Module=Permitting and a date range on a hidden range field; list all result GUIDs.
//   node city-sg-range.mjs <base> <field SubmittedOn|IssuedOn> "<MM/DD/YYYY - MM/DD/YYYY>" [out.json]
import fs from 'node:fs';
import { launch, freshContext } from './profile.mjs';
const [, , base, field, range, out] = process.argv;
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
await p.goto(`${base}/ApplicationPublic/ApplicationSearchAdvanced`, { waitUntil: 'domcontentloaded', timeout: 60000 });
await p.selectOption('select[name="Module"]', 'Permitting');
await p.evaluate(([f, v]) => { const i = document.getElementById(f); i.value = v; }, [field, range]);
await p.getByRole('button', { name: 'Search' }).last().click();
await p.waitForTimeout(5000); await p.waitForLoadState('domcontentloaded'); 
const ids = () => p.evaluate(() => [...document.querySelectorAll('[onclick*="Detail/"]')].map(e => (e.getAttribute('onclick').match(/Detail\/([0-9a-f-]+)/) || [])[1]));
const total = await p.evaluate(() => (document.body.innerText.match(/(\d[\d,]*)\s+results/) || [])[1] || (/no results|no records/i.test(document.body.innerText) ? '0' : null));
const pm = await p.evaluate(() => Math.max(0, ...[...document.querySelectorAll('[onclick*="gotoPage("]')].map(e => +((e.getAttribute('onclick').match(/gotoPage\((\d+)\)/) || [])[1] || 0))));
let all = await ids(), prev = all.join(','); console.error('page', 0, all.length, all[0]);
const pages = Math.ceil(+(total || 0) / 10);
for (let n = 1; n < Math.min(pages, +(process.env.MAXP || 60)); n++) {
  await p.evaluate(k => ApplicationSearchAdvancedResults.gotoPage(k), n);  // gotoPage is 0-based: gotoPage(1) is the second page
  // ready when the list changed from the previous page; result order is not stable across pages, so callers union several runs
  await p.waitForFunction(b => [...document.querySelectorAll('[onclick*="Detail/"]')].map(e => (e.getAttribute('onclick').match(/Detail\/([0-9a-f-]+)/) || [])[1]).join(',') !== b, prev, { timeout: 60000 }).catch(() => {});
  await p.waitForTimeout(2000);
  const g = await ids(); console.error('page', n, g.length, g[0], all.includes(g[0]) ? 'DUP' : ''); prev = g.join(','); all.push(...g);
}
const res = { base, field, range, total, pager_max: pm, ids: [...new Set(all)], at: new Date().toISOString() };
console.log(JSON.stringify({ ...res, ids: res.ids.length }));
if (out) { const old = fs.existsSync(out) ? JSON.parse(fs.readFileSync(out)) : { ids: [] }; res.ids = [...new Set([...old.ids, ...res.ids])]; res.runs = (old.runs || 0) + 1; fs.writeFileSync(out, JSON.stringify(res, null, 1)); console.log('union', res.ids.length); }
await b.close();
