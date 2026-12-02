// Leon Valley MuniDocs "Monthly Permit Reports": HEADED browser, a human solves the Cloudflare check by hand,
// then (same session) list every report and download months before 2021-11 that are not already saved.
//   node leon-valley-munidocs.mjs   (log to stdout; run with nohup)
// Same settings as profile.mjs freshContext (UA, Accept-Language, webdriver init script, args) except:
// headed full Chromium instead of headless-shell, and no resource blocking, so the person can see and use the check.
// No solvers, no cookie/token handling: the script only waits and reads the page.
import { createRequire } from 'module';
import fs from 'fs';
import crypto from 'crypto';
import { UA } from './profile.mjs';
const require = createRequire('/Users/utkuozdil/code/enact-app-repos/node_modules/');
const { chromium } = require('playwright');

const OUT = `${process.env.HOME}/bexar-data/permits-issuers/leon-valley-munidocs`;
const START = 'https://library.municode.com/tx/leon_valley/munidocs/munidocs?nodeId=misc';
const FOLDER = 'Monthly Permit Reports';
const CUTOFF = '2021-11';
const WAIT_MS = Number(process.env.LV_WAIT_MIN || 30) * 60 * 1000, POLL_MS = 5000, GAP_MS = 3000;
fs.mkdirSync(OUT, { recursive: true });
const log = (...a) => console.log(new Date().toISOString(), ...a);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const MON = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, sept: 9, oct: 10, nov: 11, dec: 12 };
function month(title, parentYear) {
  const t = title.toLowerCase();
  let m = t.match(/\b(jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)[a-z]*\.?[\s,_-]*(\d{4}|\d{2})\b/);
  if (m) { const y = m[2].length === 2 ? 2000 + +m[2] : +m[2]; return `${y}-${String(MON[m[1]]).padStart(2, '0')}`; }
  m = t.match(/\b(20\d{2}|19\d{2})[-_/.](\d{1,2})\b/); if (m && +m[2] >= 1 && +m[2] <= 12) return `${m[1]}-${m[2].padStart(2, '0')}`;
  m = t.match(/(?<!\d)(\d{1,2})[-_/.](?:\d{1,2}[-_/.])?(20\d{2}|\d{2})(?!\d)/); if (m && +m[1] >= 1 && +m[1] <= 12) { const y = m[2].length === 2 ? 2000 + +m[2] : +m[2]; return `${y}-${m[1].padStart(2, '0')}`; }
  m = t.match(/\b(jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)[a-z]*\b/); const y = (t.match(/\b(19|20)\d{2}\b/) || [])[0] || parentYear;
  if (m && y) return `${y}-${String(MON[m[1]]).padStart(2, '0')}`;
  return null;
}
const isChallenge = async p => {
  try {
    const s = await p.evaluate(() => ({ t: document.title, b: (document.body?.innerText || '').slice(0, 3000), f: !!document.querySelector('iframe[src*="challenges.cloudflare.com"], #challenge-form, #cf-challenge-running') }));
    return s.f || /just a moment|attention required|verify you are human|checking your browser|performing security verification/i.test(s.t + ' ' + s.b);
  } catch { return true; }
};
const folderVisible = p => p.evaluate(f => [...document.querySelectorAll('a')].some(a => a.innerText.trim() === f), FOLDER).catch(() => false);

const net = fs.createWriteStream(`${OUT}/network.jsonl`, { flags: 'a' });
const tocJson = [];
let blocked = null;
// Persistent context: the page lives in the app's one visible window (a non-default context window can end up hidden on macOS).
const ctx = await chromium.launchPersistentContext(fs.mkdtempSync(`${OUT}/profile-`), { headless: false, acceptDownloads: true, viewport: null, args: ['--window-position=80,60', '--window-size=1280,900'], extraHTTPHeaders: { 'Accept-Language': 'en-US,en;q=0.9' } });
const b = { close: () => ctx.close() };
const p = ctx.pages()[0] || await ctx.newPage();
await p.bringToFront();
p.on('response', async r => {
  const u = r.url(), ct = r.headers()['content-type'] || '';
  if (/municode/.test(u) && !/\.(js|css|png|svg|woff2?|ico)(\?|$)/.test(u)) net.write(JSON.stringify({ t: new Date().toISOString(), s: r.status(), ct, u }) + '\n');
  if (/\/api\/munidocs/i.test(u) && ct.includes('json') && r.status() === 200) { try { tocJson.push({ u, j: await r.json() }); } catch {} }
});
await p.goto(START, { waitUntil: 'domcontentloaded', timeout: 120000 }).catch(e => log('goto error', e.message));
log('WINDOW_OPEN url=' + START);
log('WAITING FOR HUMAN: solve the Cloudflare check in the open browser window');
const t0 = Date.now(); let ok = false, n = 0;
while (Date.now() - t0 < WAIT_MS) {
  if (!(await isChallenge(p)) && (await folderVisible(p))) { ok = true; break; }
  if (++n % 12 === 0) log(`still waiting (${Math.round((Date.now() - t0) / 60000)} min) title=${JSON.stringify(await p.title().catch(() => '?'))}`);
  await sleep(POLL_MS);
}
if (!ok) { log('RESULT challenge-not-cleared after 30 min; stopping'); await b.close(); process.exit(2); }
log('CHALLENGE_CLEARED folder tree visible');
await sleep(3000);

// Open the folder in the TOC, then expand every subfolder beneath it (one click at a time).
// The TOC link can be present but not 'visible' to Playwright; click it in the page.
log('folder link href=' + await p.evaluate(f => { const a = [...document.querySelectorAll('a')].find(x => x.innerText.trim() === f); if (a) { a.scrollIntoView(); a.click(); } return a ? a.href : null; }, FOLDER));
await sleep(5000);
if (await isChallenge(p)) { log('RESULT challenge came back after opening folder; stopping'); await b.close(); process.exit(3); }
log('folder url=' + p.url());
// List the folder by browsing it: open each folder page and read the page's own munidocsToc/children response.
const folderHref = await p.evaluate(f => [...document.querySelectorAll('a')].find(x => x.innerText.trim() === f)?.href || null, FOLDER);
const rootId = new URL(folderHref || p.url()).searchParams.get('nodeId');
log('root nodeId=' + rootId);
const listing = []; const queue = [{ id: rootId, parents: [] }]; let calls = 0;
while (queue.length && calls < 60) {
  const { id, parents } = queue.shift(); calls++;
  const want = p.waitForResponse(r => /\/api\/munidocsToc(\/children)?\?/i.test(r.url()) && r.url().includes(`nodeId=${id}&`), { timeout: 45000 }).catch(() => null);
  await p.goto(`https://library.municode.com/tx/leon_valley/munidocs/munidocs?nodeId=${id}`, { waitUntil: 'domcontentloaded', timeout: 90000 }).catch(e => log('goto error', e.message));
  const r = await want;
  if (!r) { if (await isChallenge(p)) { log('RESULT challenge came back while listing; stopping'); await b.close(); process.exit(3); } log('NO_CHILDREN_RESPONSE', id); continue; }
  if (r.status() === 403 || r.status() === 429) { log(`RESULT stopped: HTTP ${r.status()} on ${r.url()}`); await b.close(); process.exit(5); }
  let j; try { j = await r.json(); } catch { log('BAD_CHILDREN_RESPONSE', r.status(), id); continue; }
  tocJson.push({ u: r.url(), j });
  const find = (n, i) => n?.Id === i ? n : (n?.Children || []).reduce((f, c) => f || find(c, i), null);
  const kids = Array.isArray(j) ? j : (find(j, id)?.Children || []);
  log(`folder ${id} [${parents.join(' / ')}] children=${kids.length}`);
  for (const x of kids) {
    const kid = x.Id ?? x.id, head = String(x.Heading ?? x.heading ?? x.Title ?? '').trim();
    if (x.HasChildren ?? x.hasChildren) queue.push({ id: kid, parents: [...parents, head] });
    else listing.push({ title: head, nodeId: kid, parents, href: `https://library.municode.com/tx/leon_valley/munidocs/munidocs?nodeId=${kid}`, month: month(head, (parents.join(' ').match(/\b(19|20)\d{2}\b/) || [])[0]) });
  }
  await sleep(2000);
}
fs.writeFileSync(`${OUT}/toc-api.json`, JSON.stringify(tocJson, null, 1));
fs.writeFileSync(`${OUT}/listing.json`, JSON.stringify(listing, null, 1));
const months = listing.map(x => x.month).filter(Boolean).sort();
log(`LISTING ${listing.length} documents; months ${months[0] || '?'}..${months.at(-1) || '?'}; unparsed=${listing.filter(x => !x.month).length}`);
listing.filter(x => !x.month).forEach(x => log('  UNPARSED', x.title));
const have = new Set(fs.existsSync(`${OUT}/manifest.jsonl`) ? fs.readFileSync(`${OUT}/manifest.jsonl`, 'utf8').trim().split('\n').filter(Boolean).map(l => JSON.parse(l).month) : []);
const todo = listing.filter(x => x.month && x.month < CUTOFF && !have.has(x.month));
log(`TODO ${todo.length} documents before ${CUTOFF} not already saved`);

let got = 0;
for (const d of todo) {
  // Open the document page in the SPA to read its download link, then fetch the PDF in this same context.
  await p.goto(d.href, { waitUntil: 'domcontentloaded', timeout: 90000 }).catch(e => log('goto error', e.message));
  let dl = null;
  for (let i = 0; i < 10 && !dl; i++) { await sleep(1500); dl = await p.evaluate(() => [...document.querySelectorAll('a[href*="munidocDownload"]')].map(a => a.href).find(h => !/forceDownload/.test(h)) || [...document.querySelectorAll('a[href*="munidocDownload"]')].map(a => a.href)[0] || null).catch(() => null); }
  if (await isChallenge(p)) { blocked = 'challenge returned on document page'; break; }
  if (!dl) { log('NO_DOWNLOAD_LINK', d.title, d.href); await sleep(GAP_MS); continue; }
  const url = dl.replace(/\?forceDownload=true$/, '');
  const r = await ctx.request.get(url, { timeout: 120000 });
  if (r.status() === 403 || r.status() === 429) { blocked = `HTTP ${r.status()} on ${url}`; break; }
  const body = await r.body();
  if (r.status() !== 200 || body.slice(0, 4).toString() !== '%PDF') { log('BAD_RESPONSE', r.status(), r.headers()['content-type'], url); await sleep(GAP_MS); continue; }
  const filename = `leon-valley_${d.month}_${d.nodeId}.pdf`;
  fs.writeFileSync(`${OUT}/${filename}`, body);
  const rec = { url, filename, month: d.month, title: d.title, page_url: d.href, bytes: body.length, sha256: crypto.createHash('sha256').update(body).digest('hex'), fetched_at: new Date().toISOString() };
  fs.appendFileSync(`${OUT}/manifest.jsonl`, JSON.stringify(rec) + '\n');
  got++; log('SAVED', filename, body.length);
  await sleep(GAP_MS);
}
if (blocked) log('RESULT stopped: ' + blocked);
log(`DONE downloaded=${got} of ${todo.length}`);
await b.close();
process.exit(blocked ? 5 : 0);
