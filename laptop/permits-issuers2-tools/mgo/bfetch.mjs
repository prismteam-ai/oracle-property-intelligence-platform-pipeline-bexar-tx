// Approved-profile fetch: clear a non-interactive challenge on <warmup_url> once, then GET each url with the
// context's cookies (1 worker, GAP_S gap). Stops on any non-200 / challenge marker. Writes receipts.
//   node bfetch.mjs <out_dir> <urls.tsv> <warmup_url>     env GAP_S (2.5), MAX
import { launch, freshContext } from '/Users/utkuozdil/bexar-data/permits-issuers-tools/profile.mjs';
import fs from 'fs'; import path from 'path'; import crypto from 'crypto';
const [, , out, lst, warm] = process.argv; const gap = +(process.env.GAP_S || 2.5) * 1000; const mx = +(process.env.MAX || 0);
fs.mkdirSync(out, { recursive: true });
const rows = fs.readFileSync(lst, 'utf8').split('\n').filter(l => l.trim() && !l.startsWith('#')).map(l => l.split('\t'));
const MARK = /One moment, please|Just a moment|cf-chl|g-recaptcha|h-captcha|cf-turnstile|sgcaptcha|Performing security verification/;
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
const t0 = Date.now();
await p.goto(warm, { waitUntil: 'domcontentloaded', timeout: 60000 }); await p.waitForTimeout(9000);
if (MARK.test(await p.title())) { fs.writeFileSync(path.join(out, '_STOPPED.json'), JSON.stringify({ reason: 'challenge_not_cleared', url: warm })); console.error('STOPPED warmup'); await b.close(); process.exit(3); }
let n = 0, done = 0;
for (const [url, name] of rows) {
  const f = path.join(out, name); if (fs.existsSync(f) && fs.existsSync(f + '.receipt.json')) { done++; continue; }
  if (mx && n >= mx) break;
  const s = Date.now(); let r;
  try { r = await ctx.request.get(url, { timeout: 120000 }); } catch (e) { fs.writeFileSync(path.join(out, '_STOPPED.json'), JSON.stringify({ reason: 'error ' + e.message, url })); console.error('STOPPED', url); break; }
  const body = await r.body(); const st = r.status();
  if (st === 404) { fs.writeFileSync(f + '.404.json', JSON.stringify({ url, http_status: 404 })); n++; await new Promise(z => setTimeout(z, gap)); continue; }
  const head = body.slice(0, 20000).toString('latin1');
  if (st !== 200 || (MARK.test(head) && !head.startsWith('%PDF'))) { fs.writeFileSync(path.join(out, '_STOPPED.json'), JSON.stringify({ reason: st !== 200 ? 'http_' + st : 'challenge_in_200', url, http_status: st, at: new Date().toISOString() })); console.error('STOPPED', st, url); await b.close(); process.exit(3); }
  fs.writeFileSync(f, body);
  fs.writeFileSync(f + '.receipt.json', JSON.stringify({ source_http_request: { method: 'GET', url }, http_status: st, content_type: r.headers()['content-type'], bytes: body.length, sha256: crypto.createHash('sha256').update(body).digest('hex'), elapsed_s: (Date.now() - s) / 1000, captured_at: new Date().toISOString(), via: 'approved browser profile (challenge cleared on ' + warm + ')' }, null, 1));
  n++; done++; await new Promise(z => setTimeout(z, gap));
}
console.log(JSON.stringify({ fetched_this_run: n, complete: done, total: rows.length, wall_s: (Date.now() - t0) / 1000 }));
await b.close();
