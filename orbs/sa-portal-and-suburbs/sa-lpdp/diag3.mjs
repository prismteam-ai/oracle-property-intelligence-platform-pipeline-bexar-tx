// Diagnostic: same profile and UI steps as doExport, then samples page state every 15 s for 180 s.
const { launch, freshContext } = await import('/home/user/workspace/sa/profile.mjs');
const range = process.argv[2] || '08/16/2021 - 08/16/2021';
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
const t0 = Date.now(); const T = () => ((Date.now() - t0) / 1000).toFixed(1);
p.on('response', r => { if (r.status() >= 400) console.log(T(), 'HTTP', r.status(), r.url()); });
p.on('websocket', ws => { console.log(T(), 'ws open', ws.url()); ws.on('close', () => console.log(T(), 'ws close')); });
p.on('console', m => { if (/error|warn/i.test(m.type())) console.log(T(), 'console', m.type(), m.text().slice(0, 200)); });
const resp = await p.goto('https://legacypermitdataportal.sanantonio.gov/', { waitUntil: 'domcontentloaded', timeout: 60000 });
console.log(T(), 'goto', resp.status());
await p.locator('#drpissdte').waitFor({ state: 'attached' }); await p.waitForTimeout(2500);
console.log(T(), 'loaded');
const inp = p.locator('#drpissdte'); await inp.click(); await inp.fill(range); await inp.press('Enter'); await p.waitForTimeout(600);
console.log(T(), 'input value', await inp.inputValue());
await p.locator('button:has-text("Search")').last().click();
console.log(T(), 'search clicked');
for (let i = 0; i < 1; i++) {
  await p.waitForTimeout(15000);
  const txt = await p.evaluate(() => document.body.innerText);
  const m = txt.match(/\(([\d,]+) items?\)|No Records/i);
  console.log(T(), 'sample', m ? m[0] : '-', JSON.stringify(txt.replace(/\s+/g, ' ').slice(0, 300)));
  if (m) break;
}
console.log(T(), 'grid', JSON.stringify(await p.evaluate(() => ({ rows: document.querySelectorAll('table tbody tr').length, pagers: [...document.querySelectorAll('.e-pager, .e-pagercontainer, .e-parentmsgbar, [class*=pager]')].map(e => e.className + ' :: ' + e.innerText.replace(/\s+/g,' ').slice(0,200)), items: (document.body.innerText.match(/.{0,60}items?\b.{0,30}/gi) || []).slice(0,5), spinners: [...document.querySelectorAll('.e-spinner-pane')].map(e => e.className) }))));
await p.screenshot({ path: '/home/user/workspace/.amp/in/orb-backup/diag.png', fullPage: true });
await b.close();
