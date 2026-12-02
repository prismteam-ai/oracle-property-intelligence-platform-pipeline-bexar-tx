// Capture Bexar Clerk deed-index result pages with a receipt per page.
// usage: node capture-clerk.mjs <urls.txt> <outdir>
// Approved browser profile (source-access.md s3), one results page per fresh context
// (vendor session rule). Readiness: FETCH_DOCUMENTS_FULFILLED with every row's
// recordedDate inside the requested recordedDateRange and rows == min(numRecords-offset, limit).
import { launch, freshContext } from './profile.mjs';
import fs from 'fs'; import zlib from 'zlib'; import crypto from 'crypto';
const [file, outdir] = process.argv.slice(2);
fs.mkdirSync(outdir, { recursive: true });
const urls = fs.readFileSync(file, 'utf8').trim().split('\n').filter(Boolean);
const b = await launch();
const receipts = [];
for (const url of urls) {
  const ctx = await freshContext(b); const p = await ctx.newPage(); let frame = null;
  p.on('websocket', ws => ws.on('framereceived', f => { const s = String(f.payload); if (s.includes('FETCH_DOCUMENTS_FULFILLED')) frame = s; }));
  const t0 = Date.now(); const resp = await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 }).catch(() => null);
  for (let k = 0; k < 300 && !frame; k++) await p.waitForTimeout(100);
  const u = new URL(url); const mvq = {}; for (const [k, v] of u.searchParams) (mvq[k] ||= []).push(v);
  const rec = { method: 'GET', url: u.origin + u.pathname, multiValueQueryString: mvq, first_http_status: resp?.status() ?? null, captured_at: new Date().toISOString(), wall_ms: Date.now() - t0, ready: false };
  if (frame) {
    const o = JSON.parse(frame); delete o.authToken; // never persist the session token
    const rows = o.payload.data.byOrder.map(k => o.payload.data.byHash[String(k)]);
    const [a, z] = (mvq.recordedDateRange?.[0] || ',').split(',');
    const ymd = d => { const m = /^(\d+)\/(\d+)\/(\d{4})$/.exec(d || ''); return m ? m[3] + m[1].padStart(2, '0') + m[2].padStart(2, '0') : ''; };
    const inRange = rows.every(r => ymd(r.recordedDate) >= a && ymd(r.recordedDate) <= z);
    const expect = Math.min(o.payload.meta.numRecords - (+mvq.offset?.[0] || 0), +mvq.limit?.[0] || 250);
    const body = JSON.stringify(o);
    const name = `${a}-${z}-o${mvq.offset?.[0] || 0}`;
    fs.writeFileSync(`${outdir}/${name}.json.gz`, zlib.gzipSync(body));
    Object.assign(rec, { file: `${name}.json.gz`, sha256_without_token: crypto.createHash('sha256').update(body).digest('hex'), bytes: body.length, numRecords: o.payload.meta.numRecords, rows: rows.length, rows_in_range: inRange, ready: inRange && rows.length === expect });
  }
  receipts.push(rec); console.log(JSON.stringify({ url, ready: rec.ready, status: rec.first_http_status, rows: rec.rows, numRecords: rec.numRecords, ms: rec.wall_ms }));
  await ctx.close();
}
fs.writeFileSync(`${outdir}/receipts.json`, JSON.stringify(receipts, null, 1));
await b.close();
