// List SmartGov Permitting GUIDs not yet in hand: page the anonymous advanced search (Module=Permitting)
// from page 0 until MAXP pages or STOP consecutive pages whose ids are all known. Approved profile.
//   node city-sg-delta.mjs <base> <known-details-dir> <out.json> [maxPages=40] [stopAfterKnownPages=3]
import fs from 'node:fs';
import { launch, freshContext } from './profile.mjs';
const [, , base, knownDir, out, MAXP = '40', STOP = '3'] = process.argv;
const known = new Set(fs.readdirSync(knownDir));
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
await p.goto(`${base}/ApplicationPublic/ApplicationSearchAdvanced`, { waitUntil: 'domcontentloaded', timeout: 60000 });
await p.selectOption('select[name="Module"]', 'Permitting');
await p.getByRole('button', { name: 'Search' }).last().click();
const ids = () => p.evaluate(() => [...document.querySelectorAll('[onclick*="Detail/"]')].map(e => (e.getAttribute('onclick').match(/Detail\/([0-9a-f-]+)/) || [])[1]));
await p.waitForFunction(() => document.querySelectorAll('[onclick*="Detail/"]').length > 0, null, { timeout: 60000 });
await p.waitForTimeout(1500);
const total = await p.evaluate(() => (document.body.innerText.match(/(\d[\d,]*)\s+results/) || [])[1]);
const fresh = []; let knownRun = 0, prev = '';
for (let n = 0; n < +MAXP; n++) {
  if (n > 0) {
    await p.evaluate(k => ApplicationSearchAdvancedResults.gotoPage(k), n);  // 0-based
    await p.waitForFunction(b => [...document.querySelectorAll('[onclick*="Detail/"]')].map(e => (e.getAttribute('onclick').match(/Detail\/([0-9a-f-]+)/) || [])[1]).join(',') !== b, prev, { timeout: 60000 });
    await p.waitForTimeout(2000);
  }
  const got = await ids(); prev = got.join(',');
  const nw = got.filter(g => !known.has(g)); fresh.push(...nw);
  console.log(JSON.stringify({ page: n, ids: got.length, new: nw.length }));
  knownRun = nw.length ? 0 : knownRun + 1;
  if (knownRun >= +STOP) break;
}
fs.writeFileSync(out, JSON.stringify({ base, total_results: total, known: known.size, new: [...new Set(fresh)], at: new Date().toISOString() }, null, 1));
console.log('total', total, 'known', known.size, 'new', new Set(fresh).size);
await b.close();
