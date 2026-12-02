// Probe Leon Valley planning pages and MuniDocs for pre-2021 monthly permit reports.
// Attaches to the operator's Chrome over CDP, uses one tab of its own, never closes anything.
import { createRequire } from 'module';
import fs from 'fs';
import { execFile } from 'child_process';
const require = createRequire(`${process.env.HOME}/bexar-data/kirby-iworq/node_modules/`);
const { chromium } = require('playwright-core');

const DIR = `${process.env.HOME}/bexar-data/leonvalley-pre2021`;
const LOG = `${DIR}/probe.jsonl`;
const GAP = 12_000;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const log = o => { const r = { t: new Date().toISOString(), ...o }; fs.appendFileSync(LOG, JSON.stringify(r) + '\n'); console.log(JSON.stringify(r)); };
const MY_HOSTS = ['www.leonvalleytexas.gov', 'leonvalleytexas.gov', 'library.municode.com'];

const browser = await chromium.connectOverCDP('http://127.0.0.1:9333');
const ctx = browser.contexts()[0];
const host = p => { try { return new URL(p.url()).host; } catch { return ''; } };
log({ tabs_before: ctx.pages().map(host) });
let page = ctx.pages().find(p => MY_HOSTS.includes(host(p))) || await ctx.newPage();

async function challenge() {
  return page.evaluate(() => {
    const shown = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
    const fr = re => [...document.querySelectorAll('iframe')].some(f => re.test(f.src) && shown(f));
    const t = document.title + ' ' + (document.body?.innerText || '').slice(0, 3000);
    if (fr(/challenges\.cloudflare\.com/) || /verify you are human|just a moment|checking your browser|performing security verification/i.test(t)) return 'cloudflare';
    if (fr(/recaptcha|hcaptcha/)) return 'captcha';
    return null;
  }).catch(() => null);
}
async function waitHuman() {
  let k = await challenge(); if (!k) return true;
  await sleep(15_000); k = await challenge(); if (!k) return true;
  await page.bringToFront().catch(() => {});
  execFile('osascript', ['-e', 'display notification "Leon Valley: tick the check in the harvest Chrome"'], () => {});
  log({ challenge: k, url: page.url() });
  const end = Date.now() + 15 * 60_000;
  while (Date.now() < end) { await sleep(5000); if (!(await challenge())) { log({ challenge_cleared: k }); return true; } }
  log({ challenge_timeout: k }); return false;
}
async function visit(url) {
  const resp = await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 90_000 }).catch(e => (log({ url, error: e.message }), null));
  await sleep(2500);
  if (!(await waitHuman())) return null;
  const info = await page.evaluate(() => ({
    title: document.title,
    h1: [...document.querySelectorAll('h1,h2')].map(h => h.innerText.trim()).filter(Boolean).slice(0, 4),
    links: [...document.querySelectorAll('a[href]')].map(a => ({ text: a.innerText.trim().slice(0, 80), href: a.href }))
      .filter(l => /\.pdf|permit|20[01]\d|2020|archive|document|munidoc/i.test(l.href + ' ' + l.text)),
  })).catch(() => ({}));
  log({ url, status: resp?.status() ?? 0, final: page.url(), ...info });
  return { resp, info };
}
async function api(path) {
  const r = await page.evaluate(async u => { const r = await fetch(u, { credentials: 'include' }); const t = await r.text(); let j = null; try { j = JSON.parse(t); } catch {} return { s: r.status, j, n: t.length }; }, path).catch(e => ({ s: 0, e: e.message }));
  log({ api: path, status: r.s, bytes: r.n, body: r.j });
  return r;
}

const targets = ['https://www.leonvalleytexas.gov/planning/page/permits-issued'];
for (let y = 2015; y <= 2020; y++) targets.push(`https://www.leonvalleytexas.gov/planning/page/${y}-permits`);
for (const u of targets) { await visit(u); await sleep(GAP); }

// MuniDocs: open the misc listing, then list folders with the page's own API.
await visit('https://library.municode.com/tx/leon_valley/munidocs/munidocs?nodeId=misc'); await sleep(GAP);
for (const id of ['5167fb095fe52', '5167fd051ef6f']) { await api(`/api/munidocsToc/children?nodeId=${id}&productId=31288`); await sleep(GAP); }
for (const q of ['permits issued', 'monthly report 2020', 'permit 2019']) {
  await api(`/api/MunidocsContent?isAdvancedSearch=false&nodeId=misc&productId=31288&searchText=${encodeURIComponent(q)}`); await sleep(GAP);
}
log({ tabs_after: ctx.pages().map(host) });
process.exit(0);
