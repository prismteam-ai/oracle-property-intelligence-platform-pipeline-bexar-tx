// BuildSA (Accela COSA) date-window search -> "Download results" CSV. Usage: node aca-day.mjs <Module> <MM/DD/YYYY start> <end> <outfile>
import { launch, freshContext } from './profile.mjs';
import fs from 'fs';
export async function searchExport(p, module, start, end, outfile) {
  const r = await p.goto(`https://aca-prod.accela.com/COSA/Cap/CapHome.aspx?module=${module}&TabName=${module}`, { waitUntil: 'domcontentloaded', timeout: 90000 });
  const st = r.status(); const body0 = await p.content();
  if (st >= 400 || (/error code: 1015|Just a moment\.\.\.|cf-chl-|<title>Access denied/i.test(body0) && !/txtGSStartDate/.test(body0))) return { refused: true, status: st };
  await p.evaluate(([s, e]) => { const a = document.querySelector('input[id$="txtGSStartDate"]'), b = document.querySelector('input[id$="txtGSEndDate"]'); a.value = s; b.value = e; a.dispatchEvent(new Event('change')); b.dispatchEvent(new Event('change')); }, [start, end]);
  await p.locator('a[id$="btnNewSearch"]').click();
  await p.waitForFunction(() => /Showing \d|No records found|returned no results|error has occurred|records? found/i.test(document.body.innerText), null, { timeout: 180000 });
  const txt = await p.locator('body').innerText();
  if (/error has occurred/i.test(txt)) return { error: (txt.match(/An error has occurred[^\n]*/) || [''])[0] };
  if (/No records found|returned no results/i.test(txt)) { fs.writeFileSync(outfile, ''); return { rows: 0, shown: 'none' }; }
  const shown = (txt.match(/Showing [\d,]+-[\d,]+ of [\d,+]+/) || [''])[0];
  const [dl] = await Promise.all([p.waitForEvent('download', { timeout: 300000 }), p.locator('a[id$="top4btnExport"]').click()]);
  await dl.saveAs(outfile + '.part'); fs.renameSync(outfile + '.part', outfile);
  const rows = fs.readFileSync(outfile, 'utf8').split('\n').filter(l => /^"\d\d\/\d\d\/\d{4}"/.test(l)).length;
  return { rows, shown };
}
if (process.argv[1].endsWith('aca-day.mjs')) {
  const [module, start, end, out] = process.argv.slice(2);
  const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage(); const t0 = Date.now();
  console.log(JSON.stringify({ module, start, end, ...(await searchExport(p, module, start, end, out)), secs: (Date.now() - t0) / 1000 }));
  await b.close();
}
