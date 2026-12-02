import { launch, freshContext } from './profile.mjs';
const [module, start, end, outdir] = process.argv.slice(2);
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
const t0 = Date.now();
const r = await p.goto(`https://aca-prod.accela.com/COSA/Cap/CapHome.aspx?module=${module}&TabName=${module}`, { waitUntil: 'domcontentloaded', timeout: 60000 });
console.log('status', r.status(), await p.title());
const sd = p.locator('input[id$="txtGSStartDate"]'), ed = p.locator('input[id$="txtGSEndDate"]');
console.log('date inputs', await sd.count(), await ed.count());
await sd.fill(start); await ed.fill(end);
await Promise.all([p.waitForLoadState('networkidle', {timeout: 120000}).catch(()=>{}), p.locator('a[id$="btnNewSearch"]').click()]);
await p.waitForTimeout(1500);
const txt = await p.locator('body').innerText();
const m = txt.match(/Showing\s+[\d,]+-[\d,]+\s+of\s+[\d,+]+/); console.log('count', m && m[0]);
const err = txt.match(/(too many|refine|maximum)[^\n]{0,160}/i); if (err) console.log('msg', err[0]);
const exp = p.locator('a[id$="btnExport"]');
console.log('export links', await exp.count());
if (await exp.count()) {
  const [dl] = await Promise.all([p.waitForEvent('download', { timeout: 180000 }), exp.first().click()]);
  const f = `${outdir}/${module}_${start.replace(/\//g,'')}_${end.replace(/\//g,'')}.csv`; await dl.saveAs(f); console.log('saved', f);
}
console.log('secs', (Date.now()-t0)/1000);
await b.close();
