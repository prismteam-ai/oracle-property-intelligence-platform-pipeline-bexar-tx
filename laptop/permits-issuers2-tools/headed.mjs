// Plain HEADED Chromium (operator-approved 2026-11-27): its own real UA, no webdriver override, no resource blocking,
// no stealth/solver/cookie forgery. Opens pages one at a time, waits for a non-interactive check to clear by itself,
// saves HTML + receipt, and optionally downloads files in the same session. Stops on a check that does not clear.
//   node headed.mjs <out_dir> <urls.tsv> [--proxy socks5://host:1080] [--wait 45] [--gap 6]
//   urls.tsv: url<TAB>filename<TAB>mode   mode = page (save HTML + links) | file (download body via ctx.request)
// Exit 0 done, 3 refused (403/429/503), 4 needs human (check visible / not cleared). Writes <out>/_STOPPED.json.
import { createRequire } from 'module'; import fs from 'fs'; import path from 'path'; import crypto from 'crypto';
const require = createRequire('/Users/utkuozdil/code/enact-app-repos/node_modules/');
const { chromium } = require('playwright');
const a = process.argv.slice(2); const out = a[0], list = a[1];
const opt = k => { const i = a.indexOf(k); return i > 0 ? a[i + 1] : null; };
const proxy = opt('--proxy'), WAIT = +(opt('--wait') || 45) * 1000, GAP = +(opt('--gap') || 6) * 1000;
fs.mkdirSync(out, { recursive: true });
const log = (...x) => console.log(new Date().toISOString(), ...x);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const rows = fs.readFileSync(list, 'utf8').split('\n').filter(l => l.trim() && !l.startsWith('#')).map(l => l.split('\t'));
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const state = async p => p.evaluate(() => ({ t: document.title, b: (document.body?.innerText || '').slice(0, 4000),
  cf: !!document.querySelector('#challenge-form, #cf-challenge-running, iframe[src*="challenges.cloudflare.com"]'),
  cap: !!document.querySelector('iframe[src*="recaptcha"], .g-recaptcha, .h-captcha, iframe[src*="hcaptcha"], .cf-turnstile') })).catch(() => ({ t: '', b: '', cf: true, cap: false }));
const isCheck = s => s.cf || /just a moment|attention required|verify you are human|checking your browser|performing security verification|sorry, you have been blocked/i.test(s.t + ' ' + s.b);
const stop = async (ctx, code, reason, url) => { fs.writeFileSync(path.join(out, '_STOPPED.json'), JSON.stringify({ reason, url, at: new Date().toISOString(), proxy }, null, 1)); log('STOPPED', reason, url); await ctx.close(); process.exit(code); };
const ctx = await chromium.launchPersistentContext(fs.mkdtempSync('/tmp/headed-profile-'), { headless: false, acceptDownloads: true, viewport: null,
  args: ['--window-position=80,60', '--window-size=1280,900'], extraHTTPHeaders: { 'Accept-Language': 'en-US,en;q=0.9' }, ...(proxy ? { proxy: { server: proxy } } : {}) });
const p = ctx.pages()[0] || await ctx.newPage();
let n = 0;
for (const [url, name, mode = 'page'] of rows) {
  const fp = path.join(out, name), rp = fp + '.receipt.json';
  if (fs.existsSync(fp) && fs.existsSync(rp)) continue;
  const t0 = Date.now();
  if (mode === 'file') {
    const r = await ctx.request.get(url, { timeout: 120000 }).catch(e => null);
    if (!r) await stop(ctx, 3, 'request error', url);
    const body = await r.body();
    if ([403, 429, 503].includes(r.status())) await stop(ctx, 3, `http_${r.status()}`, url);
    if (r.status() === 404) { log('404', url); continue; }
    if (/text\/html/.test(r.headers()['content-type'] || '') && isCheck({ t: '', b: body.slice(0, 20000).toString(), cf: /challenge-form|cf-chl/.test(body.slice(0, 20000).toString()) })) await stop(ctx, 4, 'check on file request', url);
    fs.mkdirSync(path.dirname(fp), { recursive: true }); fs.writeFileSync(fp, body);
    fs.writeFileSync(rp, JSON.stringify({ source_http_request: { method: 'GET', url }, http_status: r.status(), content_type: r.headers()['content-type'], bytes: body.length, sha256: sha(body), elapsed_s: (Date.now() - t0) / 1000, browser: 'headed chromium (own UA)', proxy, captured_at: new Date().toISOString() }, null, 1));
    log('FILE', r.status(), body.length, name);
  } else {
    let status = null;
    const resp = await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 90000 }).catch(e => { log('goto error', e.message); return null; });
    status = resp ? resp.status() : null;
    let s = await state(p), cleared = !isCheck(s);
    while (!cleared && Date.now() - t0 < WAIT) { await sleep(2500); s = await state(p); cleared = !isCheck(s); }
    if (s.cap) await stop(ctx, 4, 'visible CAPTCHA widget', url);
    if (!cleared) await stop(ctx, 4, `check did not clear in ${WAIT / 1000}s: ${s.t}`, url);
    if (!resp && !s.b) await stop(ctx, 3, 'navigation failed (timeout/refused)', url);
    await sleep(2500);
    const html = await p.content(); const links = await p.evaluate(() => [...document.querySelectorAll('a[href]')].map(x => [x.href, x.innerText.trim().slice(0, 120)]));
    fs.mkdirSync(path.dirname(fp), { recursive: true }); fs.writeFileSync(fp, html); fs.writeFileSync(fp + '.links.json', JSON.stringify(links));
    fs.writeFileSync(rp, JSON.stringify({ source_http_request: { method: 'GET', url }, final_url: p.url(), first_status: status, title: await p.title(), bytes: Buffer.byteLength(html), sha256: sha(html), cleared_after_s: (Date.now() - t0) / 1000, browser: 'headed chromium (own UA)', proxy, captured_at: new Date().toISOString() }, null, 1));
    log('PAGE', status, (Date.now() - t0) / 1000, JSON.stringify(await p.title()), name, 'links=' + links.length);
  }
  n++; await sleep(GAP);
}
log('DONE', n); await ctx.close();
