// SA Legacy Permit Data Portal capture (approved browser profile, source-access.md §3).
// Usage: node lpdp-capture.mjs export "MM/DD/YYYY - MM/DD/YYYY" ... | detail <A/P#> ...
// Writes captures + receipts under $OUT (default /tmp/bexar-transform-sa-permits/samples/raw).
// Blazor Server: data arrives over the SignalR circuit and Export is a base64 data: URL, so no
// replayable HTTP request exists per record; the receipt records the UI actions instead.
// Approved browser profile module: PROFILE_MJS (absolute path), default /tmp/bexar-runner/profile.mjs.
const { launch, freshContext } = await import(process.env.PROFILE_MJS || '/tmp/bexar-runner/profile.mjs');
import fs from 'fs'; import zlib from 'zlib'; import crypto from 'crypto';
const PORTAL = 'https://legacypermitdataportal.sanantonio.gov/';
const OUT = process.env.OUT || '/tmp/bexar-transform-sa-permits/samples/raw';
const [mode, ...items] = process.argv.slice(2);
fs.mkdirSync(`${OUT}/export`, { recursive: true }); fs.mkdirSync(`${OUT}/detail`, { recursive: true });
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
async function load(p) {
  await p.goto(PORTAL, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await p.locator('#drpissdte').waitFor({ state: 'attached' }); await p.waitForTimeout(2500);
}
async function doExport(p, range) {
  await load(p);
  const inp = p.locator('#drpissdte'); await inp.click(); await inp.fill(range); await inp.press('Enter'); await p.waitForTimeout(600);
  await p.locator('button:has-text("Search")').last().click();
  await p.waitForFunction(() => /\(\d[\d,]* items?\)|No Records/i.test(document.body.innerText), null, { timeout: 180000 });
  const txt = await p.evaluate(() => document.body.innerText);
  const n = +((txt.match(/\(([\d,]+) items?\)/) || [0, '0'])[1].replace(/,/g, ''));
  if (!n) throw new Error('no rows');
  const [dl] = await Promise.all([p.waitForEvent('download', { timeout: 240000 }), p.locator('text=/^\\s*Export\\s*$/').first().click()]);
  const name = range.replace(/\D+/g, '_'); const f = `${OUT}/export/issued_${name}.xlsx`; await dl.saveAs(f);
  const buf = fs.readFileSync(f);
  const receipt = { kind: 'lpdp-export', portal: PORTAL, captured_at: new Date().toISOString(), ui_actions: [{ field: 'Issued Date (#drpissdte)', value: range }, { click: 'Search' }, { click: 'Export' }], reported_items: n, file: `export/issued_${name}.xlsx`, bytes: buf.length, sha256: sha(buf), suggested_filename: dl.suggestedFilename() };
  fs.writeFileSync(`${f}.receipt.json`, JSON.stringify(receipt, null, 1));
  return receipt;
}
async function doDetail(p, apno) {
  await load(p);
  await p.locator('#tbApno').click(); await p.locator('#tbApno').pressSequentially(apno, { delay: 40 }); await p.locator('#tbApno').press('Tab'); await p.waitForTimeout(800);
  await p.locator('button:has-text("Search")').last().click();
  await p.waitForFunction(a => [...document.querySelectorAll('table tbody tr')].some(r => r.innerText.split('\t')[0].trim() === a) || /No Records/i.test(document.body.innerText), apno, { timeout: 90000 });
  const gridRow = await p.evaluate(a => [...document.querySelectorAll('table tbody tr')].find(r => r.innerText.split('\t')[0].trim() === a)?.outerHTML || null, apno);
  if (!gridRow) throw new Error('not found');
  const hits = await p.evaluate(() => document.querySelectorAll('table tbody tr').length);
  await p.locator('table tbody tr').filter({ hasText: apno }).first().click();
  await p.waitForFunction(a => [...document.querySelectorAll('input')].some(i => i.value === a) && document.querySelector('#batadded13'), apno, { timeout: 60000 });
  await p.waitForTimeout(1200);
  const tabs = await p.evaluate(() => [...document.querySelectorAll('.e-tab .e-toolbar-item')].map(t => t.innerText.trim()).filter(Boolean));
  const parts = [`<title>A/P ${apno}</title>`, `<section data-capture="grid-row"><table>${gridRow}</table></section>`];
  const full = [];
  for (const tab of tabs) {
    const t = p.locator('.e-tab .e-toolbar-item').filter({ hasText: tab }).first();
    await t.click(); await p.waitForTimeout(2000);
    // wait for a grid or input in the active pane
    await p.waitForFunction(() => document.querySelector('.e-tab .e-content .e-item.e-active')?.innerText.trim().length > 20, null, { timeout: 30000 }).catch(() => {});
    const pane = await p.evaluate(() => document.querySelector('.e-tab .e-content .e-item.e-active')?.outerHTML || '');
    // freeze input/textarea values into attributes so the saved container carries them
    const frozen = await p.evaluate(() => { const pn = document.querySelector('.e-tab .e-content .e-item.e-active'); if (!pn) return ''; const c = pn.cloneNode(true); const src = pn.querySelectorAll('input,textarea'); c.querySelectorAll('input,textarea').forEach((e, i) => { const v = src[i].value; if (e.tagName === 'TEXTAREA') e.textContent = v; else e.setAttribute('value', v); }); return c.outerHTML; });
    if (!pane) throw new Error(`empty tab ${tab}`);
    parts.push(`<section data-tab="${tab.replace(/"/g, '')}">${frozen}</section>`);
    full.push(await p.content());
  }
  const html = `<!doctype html><html><head><meta charset="utf-8">${parts[0]}</head><body>${parts.slice(1).join('\n')}</body></html>`;
  const f = `${OUT}/detail/${apno}.html`; fs.writeFileSync(f, html);
  const gz = zlib.gzipSync(Buffer.from(full.join('\n<!-- next tab -->\n'))); fs.writeFileSync(`${OUT}/detail/${apno}.full.html.gz`, gz);
  const receipt = { kind: 'lpdp-detail', portal: PORTAL, captured_at: new Date().toISOString(), ui_actions: [{ field: 'A/P # (#tbApno)', value: apno }, { click: 'Search' }, { click: `grid row ${apno}` }, ...tabs.map(t => ({ click: `tab ${t}` }))], search_hits: hits, tabs, file: `detail/${apno}.html`, bytes: Buffer.byteLength(html), sha256: sha(html), full_page_gz: `detail/${apno}.full.html.gz`, full_page_sha256: sha(gz) };
  fs.writeFileSync(`${f}.receipt.json`, JSON.stringify(receipt, null, 1));
  return receipt;
}
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
for (const it of items) {
  const t0 = Date.now(); let ok = false;
  for (let a = 0; a < 3 && !ok; a++) {
    try { const r = mode === 'export' ? await doExport(p, it) : await doDetail(p, it); ok = true; console.log(JSON.stringify({ it, ok: 1, attempt: a, s: (Date.now() - t0) / 1000, bytes: r.bytes, extra: r.reported_items ?? r.tabs })); }
    catch (e) { console.log(JSON.stringify({ it, ok: 0, attempt: a, err: e.message.split('\n')[0] })); }
  }
}
await b.close();
