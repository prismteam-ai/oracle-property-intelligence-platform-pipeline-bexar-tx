// Resumable BuildSA (Accela COSA) index capture: one CSV per module x window, receipt per file,
// state in <out>/state.json. Stops the whole source on any refusal (1015 / 403 / challenge).
// Usage: node aca-run.mjs --out DIR --modules Building,Fire --from 2020-11 --to 2026-11 --unit month|day --workers N [--limit K] [--gap-ms MS]
import { launch, freshContext } from './profile.mjs';
import { searchExport } from './aca-day.mjs';
import fs from 'fs'; import crypto from 'crypto'; import path from 'path';
const a = Object.fromEntries(process.argv.slice(2).join(' ').split('--').filter(Boolean).map(s => { const [k, ...v] = s.trim().split(' '); return [k, v.join(' ')]; }));
const OUT = a.out, mods = a.modules.split(','), W = +(a.workers || 1), unit = a.unit || 'month', LIMIT = +(a.limit || 1e9), GAP = +(a['gap-ms'] || 0);
fs.mkdirSync(path.join(OUT, 'raw'), { recursive: true });
const stFile = path.join(OUT, 'state.json');
const st = fs.existsSync(stFile) ? JSON.parse(fs.readFileSync(stFile)) : { done: {}, failed: {}, refusals: 0 };
const save = () => { fs.writeFileSync(stFile + '.tmp', JSON.stringify(st)); fs.renameSync(stFile + '.tmp', stFile); };
const pad = n => String(n).padStart(2, '0'), us = d => `${pad(d.getUTCMonth() + 1)}/${pad(d.getUTCDate())}/${d.getUTCFullYear()}`, iso = d => d.toISOString().slice(0, 10);
const wins = []; const [fy, fm] = a.from.split('-').map(Number), [ty, tm] = a.to.split('-').map(Number);
for (let d = new Date(Date.UTC(fy, fm - 1, +(a['from-day'] || 1))); d <= new Date(Date.UTC(ty, tm, 0)); ) {
  const e = unit === 'week' ? new Date(Math.min(d.getTime() + 6 * 86400000, Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0))) : unit === 'day' ? new Date(d) : unit === 'year' ? new Date(Math.min(Date.UTC(d.getUTCFullYear() + (+(a['span-years'] || 1)) - 1, 11, 31), Date.UTC(ty, tm, 0))) : new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0));
  for (const m of mods) wins.push({ m, s: new Date(d), e });
  d = new Date(e.getTime() + 86400000);
}
const todo = wins.filter(w => !st.done[`${w.m}|${iso(w.s)}|${iso(w.e)}`]).slice(0, LIMIT);
console.log(`windows ${wins.length}, todo ${todo.length}, workers ${W}`);
let stop = false, n = 0; const t0 = Date.now(), log = fs.createWriteStream(path.join(OUT, 'run.log'), { flags: 'a' });
async function worker(id) {
  const b = await launch(); let ctx = await freshContext(b), p = await ctx.newPage();
  while (!stop && todo.length) {
    const w = todo.shift(), key = `${w.m}|${iso(w.s)}|${iso(w.e)}`, f = path.join(OUT, 'raw', `${w.m}_${iso(w.s)}_${iso(w.e)}.csv`);
    await ctx.close().catch(()=>{}); ctx = await freshContext(b); p = await ctx.newPage();
    const t1 = Date.now(); let r;
    try { r = await searchExport(p, w.m, us(w.s), us(w.e), f); } catch (e) { r = { error: String(e).slice(0, 200) }; }
    const secs = (Date.now() - t1) / 1000;
    if (r.refused) { st.refusals++; stop = true; log.write(JSON.stringify({ t: new Date().toISOString(), key, ...r, note: 'REFUSAL - source stopped' }) + '\n'); break; }
    if (r.error) { st.failed[key] = (st.failed[key] || 0) + 1; todo.push(w); log.write(JSON.stringify({ t: new Date().toISOString(), key, ...r, secs }) + '\n');
      if (st.failed[key] >= 3) { todo.pop(); }
      await ctx.close(); ctx = await freshContext(b); p = await ctx.newPage(); save(); continue; }
    const buf = fs.readFileSync(f);
    const rec = { source: 'BuildSA Accela Citizen Access (City of San Antonio)', request: { method: 'GET+POSTBACK', url: `https://aca-prod.accela.com/COSA/Cap/CapHome.aspx?module=${w.m}&TabName=${w.m}`, form: { txtGSStartDate: us(w.s), txtGSEndDate: us(w.e), action: 'btnNewSearch then top4btnExport (Download results)' } }, captured_at: new Date().toISOString(), bytes: buf.length, sha256: crypto.createHash('sha256').update(buf).digest('hex'), rows: r.rows, shown: r.shown, secs };
    fs.writeFileSync(f + '.receipt.json', JSON.stringify(rec, null, 1));
    st.done[key] = { rows: r.rows, secs }; n++; save();
    log.write(JSON.stringify({ t: rec.captured_at, key, rows: r.rows, secs, worker: id }) + '\n');
    const SLOW = +(a['slow-s'] || 0), COOL = +(a['cool-ms'] || 0);
    if (SLOW && secs > SLOW && COOL) { log.write(JSON.stringify({ t: new Date().toISOString(), note: `slow window ${secs}s > ${SLOW}s, cooling ${COOL / 1000}s` }) + '\n'); await new Promise(z => setTimeout(z, COOL)); }
    else if (GAP) await new Promise(z => setTimeout(z, GAP));
  }
  await b.close();
}
await Promise.all(Array.from({ length: W }, (_, i) => worker(i)));
const el = (Date.now() - t0) / 1000;
console.log(JSON.stringify({ completed: n, secs: el, s_per_window: +(el / Math.max(n, 1)).toFixed(1), stopped_on_refusal: stop, remaining: todo.length, failed: st.failed }));
