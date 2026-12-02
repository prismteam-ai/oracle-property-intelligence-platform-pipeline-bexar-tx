// Resumable Bexar County Clerk deed-index day-page capture, optionally over several exits.
//
//   node capture-days.mjs --out ~/bexar-data/clerk [--from 2000-01-01] [--to YYYY-MM-DD]
//        [--days-file days.txt] [--order desc] [--label full]
//        [--exits direct:3,dal=us-dal-wg-socks5-001:2,atl=us-atl-wg-socks5-001:2]
//        [--spares den=us-den-wg-socks5-101,bos=us-bos-wg-socks5-101] [--spare-workers 2]
//        [--trial-minutes 15]        # stop after N minutes (speed trials)
//
// Exits: `direct` is the machine's own tunnel (max 3 workers); `name=<mullvad socks relay>`
// is a Mullvad SOCKS5 relay (`<relay>.relays.mullvad.net:1080`, max 2 workers). Each worker
// has its own browser (approved profile, profile.mjs) and opens one results page per fresh
// context. Every exit is checked with am.i.mullvad.net (DNS through the proxy) before use;
// its address is written into each receipt.
//
// One task = one recording day: page offset 0, then 250, 500, ... until numRecords is
// covered. Readiness per page: a FETCH_DOCUMENTS_FULFILLED frame whose rows all fall on
// the requested day and rows == min(numRecords - offset, 250); numRecords 0 is a valid
// empty day.
//
// Per-exit rules:
//  - Clerk refusal = HTTP 429/403, a page with no data frame, or a short/out-of-range page.
//    The exit pauses (30 s doubling to 10 min) and retries the page (6 attempts per page).
//    3 refusals within 20 pages lower that exit's active workers by 1; 150 clean pages
//    raise them again.
//  - A proxy exit with 3 refusals in 10 min is dropped. If more than one proxy exit was
//    refused within 10 min, all proxy exits are dropped (direct only).
//  - A proxy connection failure takes only that exit out for 5 min; it is not a refusal.
//    The day goes back to the queue.
// Failover: if `direct` gets no ready page for >10 min while it keeps being refused, the
// whole run moves to one checked spare exit and logs the switch; direct is probed every
// 30 min (one real page) and the run moves back when it works.
//
// Layout under --out: pages/<YYYY>/<YYYYMMDD>-o<off>.json.gz (frame without authToken),
// receipts/<YYYY>/..json, days/<YYYY>/<YYYYMMDD>.json (done), failed/, events.log,
// switches.log, progress.json (every 60 s), capture.lock. Resume skips finished days and
// ready pages.
import { launch, freshContext } from './profile.mjs';
import fs from 'fs'; import path from 'path'; import zlib from 'zlib'; import crypto from 'crypto'; import os from 'os';
import { execFileSync } from 'child_process';

const arg = (k, d) => { const i = process.argv.indexOf(`--${k}`); return i > 0 ? process.argv[i + 1] : d; };
const OUT = path.resolve(arg('out', path.join(os.homedir(), 'bexar-data/clerk')).replace(/^~/, os.homedir()));
const ORDER = arg('order', 'desc'); const LABEL = arg('label', 'full');
const TRIAL_MIN = +arg('trial-minutes', 0);
const LIMIT = 250; const MAX_ATTEMPTS = 6; const MIN = 60e3;
const BASE = 'https://bexar.tx.publicsearch.us/results';
const iso = (d) => d.toISOString().slice(0, 10);
const FROM = arg('from', '2000-01-01'); const TO = arg('to', iso(new Date()));

function parseExits(spec, defWorkers) {
  return (spec || '').split(',').filter(Boolean).map((s) => {
    const [lhs, w] = s.split(':'); const [name, relay] = lhs.includes('=') ? lhs.split('=') : [lhs, null];
    const max = name === 'direct' ? 3 : 2;
    return { name, relay, maxWorkers: Math.min(max, +(w || defWorkers)) };
  });
}
const EXITS = parseExits(arg('exits', 'direct:3'), 3);
const SPARES = parseExits(arg('spares', ''), +arg('spare-workers', 2));

for (const d of ['pages', 'receipts', 'days', 'failed']) fs.mkdirSync(path.join(OUT, d), { recursive: true });
const LOCK = path.join(OUT, 'capture.lock');
if (fs.existsSync(LOCK)) {
  const pid = +fs.readFileSync(LOCK, 'utf8').trim();
  let alive = false; try { process.kill(pid, 0); alive = true; } catch {}
  if (alive) { console.error(`another capture is running (pid ${pid}); exiting`); process.exit(2); }
}
fs.writeFileSync(LOCK, String(process.pid));
const unlock = () => { try { if (fs.readFileSync(LOCK, 'utf8').trim() === String(process.pid)) fs.unlinkSync(LOCK); } catch {} };
process.on('exit', unlock);
let stopping = false;
for (const s of ['SIGINT', 'SIGTERM']) process.on(s, () => { stopping = true; logSwitch({ event: 'stop-requested', signal: s }); });

let days = [];
if (arg('days-file')) days = fs.readFileSync(arg('days-file'), 'utf8').split(/\s+/).filter(Boolean).map((s) => s.replace(/-/g, ''));
else for (let d = new Date(FROM + 'T00:00:00Z'); iso(d) <= TO; d.setUTCDate(d.getUTCDate() + 1)) days.push(iso(d).replace(/-/g, ''));
days.sort(); if (ORDER === 'desc') days.reverse();

const p = (kind, ymd, off) => path.join(OUT, kind, ymd.slice(0, 4), off == null ? `${ymd}.json` : `${ymd}-o${off}.json${kind === 'pages' ? '.gz' : ''}`);
const isDone = (ymd) => fs.existsSync(p('days', ymd));
const readyReceipt = (ymd, off) => { try { const r = JSON.parse(fs.readFileSync(p('receipts', ymd, off), 'utf8')); return r.ready ? r : null; } catch { return null; } };
const writeAtomic = (f, data) => { fs.mkdirSync(path.dirname(f), { recursive: true }); const t = `${f}.${process.pid}.tmp`; fs.writeFileSync(t, data); fs.renameSync(t, f); };
const events = fs.createWriteStream(path.join(OUT, 'events.log'), { flags: 'a' });
function logSwitch(o) { fs.appendFileSync(path.join(OUT, 'switches.log'), JSON.stringify({ at: new Date().toISOString(), pid: process.pid, label: LABEL, ...o }) + '\n'); }

const queue = days.filter((d) => !isDone(d));
const total = days.length; const doneAtStart = total - queue.length;
const t0 = Date.now(); const startedAt = new Date().toISOString();
const g = { pages: 0, rows: 0, days: 0, failed_days: new Set(), page_times: [], mode: 'normal', direct_only_since: null, failover: null };

function countPagesOnDisk() { let n = 0; for (const y of fs.readdirSync(path.join(OUT, 'receipts'))) n += fs.readdirSync(path.join(OUT, 'receipts', y)).filter((f) => f.endsWith('.json')).length; return n; }
const pagesAtStart = countPagesOnDisk();

function checkExit(relay) {
  const args = ['-sS', '--max-time', '20', ...(relay ? ['--socks5-hostname', `${relay}.relays.mullvad.net:1080`] : []), 'https://am.i.mullvad.net/json'];
  try { const d = JSON.parse(execFileSync('curl', args, { encoding: 'utf8' })); return { ip: d.ip, city: d.city, hostname: d.mullvad_exit_ip_hostname, org: d.organization, mullvad: d.mullvad_exit_ip }; }
  catch (e) { return { error: String(e.message || e).slice(0, 120) }; }
}
function makeExit(def) {
  return { ...def, state: 'pending', active: def.maxWorkers, pause_until: 0, backoff_ms: 30000, recent: [], clean: 0,
    refusal_times: [], last_ready_at: Date.now(), first_unresolved_refusal_at: null,
    pages: 0, rows: 0, http_429: 0, http_403: 0, no_frame: 0, bad_page: 0, proxy_errors: 0, retries: 0, page_times: [], info: null, dropped_reason: null };
}
const exits = new Map();
function activate(def, why) {
  const info = checkExit(def.relay);
  const e = exits.get(def.name) || makeExit(def); exits.set(def.name, e); e.info = info;
  if (info.error || (def.relay && !info.mullvad)) { e.state = 'unverified'; logSwitch({ event: 'exit-check-failed', exit: def.name, relay: def.relay, info, why }); return null; }
  e.state = 'active'; e.dropped_reason = null; e.last_ready_at = Date.now(); e.first_unresolved_refusal_at = null;
  logSwitch({ event: 'exit-active', exit: def.name, relay: def.relay, ip: info.ip, city: info.city, workers: e.maxWorkers, why });
  return e;
}
function drop(e, reason) { if (e.state !== 'active') return; e.state = 'dropped'; e.dropped_reason = reason; logSwitch({ event: 'exit-dropped', exit: e.name, reason }); }

const recentCount = (arr, ms) => arr.filter((t) => t > Date.now() - ms).length;
function rate(times, winMs) { const now = Date.now(); const span = Math.max(Math.min(winMs, now - t0) / 3600e3, 1 / 60); return Math.round(recentCount(times, winMs) / span); }

function writeProgress(state = 'running') {
  const now = Date.now(); const win = 30 * MIN;
  const dayTimes = g.page_times.filter((t) => t.dayDone).map((t) => t.at);
  const daysPerH = rate(dayTimes, win);
  const daysDone = doneAtStart + g.days; const remaining = total - daysDone;
  const etaH = daysPerH > 0 ? remaining / daysPerH : null;
  const ex = {};
  for (const e of exits.values()) ex[e.name] = { relay: e.relay ? `${e.relay}.relays.mullvad.net:1080` : null, exit_ip: e.info?.ip ?? null, exit_city: e.info?.city ?? null, exit_hostname: e.info?.hostname ?? null,
    state: e.state, dropped_reason: e.dropped_reason, max_workers: e.maxWorkers, active_workers: e.active, pages: e.pages, rows: e.rows,
    http_429: e.http_429, http_403: e.http_403, no_frame: e.no_frame, bad_page: e.bad_page, refusals_10min: recentCount(e.refusal_times, 10 * MIN), refusal_episodes_10min: recentCount(e.episode_times || [], 10 * MIN),
    proxy_errors: e.proxy_errors, retries: e.retries, rate_pages_per_hour_15min: rate(e.page_times, 15 * MIN), paused_until: e.pause_until > now ? new Date(e.pause_until).toISOString() : null };
  const out = {
    label: LABEL, state, pid: process.pid, mode: g.mode, failover: g.failover, range: [days.at(-1), days[0]].sort(), order: ORDER,
    days_total: total, days_done: daysDone, days_remaining: remaining, days_failed: g.failed_days.size, failed_days: [...g.failed_days].slice(0, 50),
    pages_done: pagesAtStart + g.pages, pages_this_run: g.pages, rows_this_run: g.rows,
    rate_pages_per_hour: rate(g.page_times.map((t) => t.at), win), rate_pages_per_hour_15min: rate(g.page_times.map((t) => t.at), 15 * MIN), rate_days_per_hour: daysPerH,
    rate_window_min: Math.round(Math.min(win, now - t0) / MIN),
    eta_hours: etaH == null ? null : +etaH.toFixed(2), eta_at: etaH == null ? null : new Date(now + etaH * 3600e3).toISOString(),
    http_429: [...exits.values()].reduce((a, e) => a + e.http_429, 0), no_frame: [...exits.values()].reduce((a, e) => a + e.no_frame, 0),
    exits: ex, started_at: startedAt, updated_at: new Date().toISOString(), out_dir: OUT,
  };
  writeAtomic(path.join(OUT, LABEL === 'full' ? 'progress.json' : `progress-${LABEL}.json`), JSON.stringify(out, null, 1));
  return out;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ymdOf = (mdy) => { const m = /^(\d+)\/(\d+)\/(\d{4})$/.exec(mdy || ''); return m ? m[3] + m[1].padStart(2, '0') + m[2].padStart(2, '0') : ''; };
const PROXY_ERR = /ERR_PROXY|ERR_SOCKS|ERR_TUNNEL|ERR_CONNECTION_REFUSED|ERR_CONNECTION_RESET|ERR_CONNECTION_CLOSED|ERR_NAME_NOT_RESOLVED|ERR_ADDRESS_UNREACHABLE|ERR_TIMED_OUT|ERR_CONNECTION_TIMED_OUT|ERR_EMPTY_RESPONSE/;

async function fetchPage(browser, e, ymd, off) {
  const qs = { department: ['RP'], docTypes: ['DEED'], limit: [String(LIMIT)], offset: [String(off)], recordedDateRange: [`${ymd},${ymd}`], searchType: ['advancedSearch'] };
  const url = `${BASE}?${Object.entries(qs).map(([k, v]) => `${k}=${encodeURIComponent(v[0])}`).join('&')}`;
  const ctx = await freshContext(browser); const page = await ctx.newPage(); let frame = null;
  page.on('websocket', (ws) => ws.on('framereceived', (f) => { const s = String(f.payload); if (s.includes('FETCH_DOCUMENTS_FULFILLED')) frame = s; }));
  const t = Date.now(); let status = null; let navError = null;
  try { const resp = await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 }); status = resp?.status() ?? null; } catch (err) { navError = String(err.message || err).split('\n')[0].slice(0, 160); }
  if (!navError && status !== 429) for (let k = 0; k < 300 && !frame; k++) await page.waitForTimeout(100);
  await ctx.close().catch(() => {});
  const rec = { method: 'GET', url: BASE, multiValueQueryString: qs, first_http_status: status, captured_at: new Date().toISOString(), wall_ms: Date.now() - t, ready: false, day: ymd, offset: off,
    exit: { name: e.name, relay: e.relay ? `${e.relay}.relays.mullvad.net` : null, ip: e.info?.ip ?? null } };
  if (!frame) {
    if (navError && PROXY_ERR.test(navError) && e.relay) rec.failure = 'proxy-connection';
    else rec.failure = status === 429 ? 'http-429' : status === 403 ? 'http-403' : navError ? 'nav-error' : 'no-frame';
    if (navError) rec.nav_error = navError;
    return rec;
  }
  const o = JSON.parse(frame); delete o.authToken; // never persist the session token
  const rows = o.payload.data.byOrder.map((k) => o.payload.data.byHash[String(k)]);
  const n = o.payload.meta.numRecords; const expect = Math.max(0, Math.min(n - off, LIMIT));
  const inRange = rows.every((r) => ymdOf(r.recordedDate) === ymd);
  const body = JSON.stringify(o);
  Object.assign(rec, { file: path.relative(OUT, p('pages', ymd, off)), sha256_without_token: crypto.createHash('sha256').update(body).digest('hex'), bytes: body.length, numRecords: n, rows: rows.length, rows_in_range: inRange, ready: inRange && rows.length === expect });
  if (!rec.ready) rec.failure = inRange ? 'short-page' : 'rows-out-of-range';
  else writeAtomic(p('pages', ymd, off), zlib.gzipSync(body));
  return rec;
}

// Worker control (revised 2026-11-26 16:10 UTC after the direct run fell 3 -> 1 worker):
// Clerk refusals on direct are short Cloudflare challenge waves that hit every concurrent
// worker at once and clear on the next attempt (28/29 403s retried OK ~40 s later; refusal
// rate 1.8% at 3 workers, 0.7% at 2, 2.0% at 1 -- not load-related). So refusals within
// 90 s of each other are one episode; a worker is dropped only for 5 episodes in 10 min or
// a page that is refused again on retry (baseline max: 4 episodes in 10 min; 1 retry refusal
// in ~5,000 pages), and raised after 60 clean pages with no refusal
// in the last 10 min. Backoff advances once per episode.
const EPISODE_MS = 90e3;
function onReady(e) {
  e.last_ready_at = Date.now(); e.first_unresolved_refusal_at = null;
  e.clean += 1;
  if (e.clean >= 60 && e.active < e.maxWorkers && recentCount(e.refusal_times, 10 * MIN) === 0) { e.active += 1; e.clean = 0; logSwitch({ event: 'workers-up', exit: e.name, active: e.active }); }
  e.backoff_ms = Math.max(30000, e.backoff_ms / 2);
}
function onRefusal(e, attempt = 1) {
  const now = Date.now(); const last = e.refusal_times.at(-1) ?? 0;
  e.refusal_times.push(now); e.first_unresolved_refusal_at ??= now; e.clean = 0;
  const newEpisode = now - last > EPISODE_MS;
  if (newEpisode) (e.episode_times ||= []).push(now);
  const episodes10 = recentCount(e.episode_times || [], 10 * MIN);
  if (e.active > 1 && (attempt >= 2 || (newEpisode && episodes10 >= 5))) {
    e.active -= 1; logSwitch({ event: 'workers-down', exit: e.name, active: e.active, reason: attempt >= 2 ? 'page refused again on retry' : '5 refusal episodes in 10 min' });
  }
  e.pause_until = Math.max(e.pause_until, now + e.backoff_ms);
  if (newEpisode) e.backoff_ms = Math.min(600000, e.backoff_ms * 2);
  if (e.relay && g.mode === 'normal') {
    if (recentCount(e.refusal_times, 10 * MIN) >= 3) drop(e, '3 Clerk refusals in 10 min');
    const refusedProxies = [...exits.values()].filter((x) => x.relay && x.name !== g.failover?.spare && recentCount(x.refusal_times, 10 * MIN) > 0);
    if (refusedProxies.length > 1) { for (const x of exits.values()) if (x.relay) drop(x, 'more than one proxy exit refused within 10 min -> direct only'); g.direct_only_since = new Date().toISOString(); }
  }
}

// Returns 'done' | 'failed' | 'requeue'
async function doDay(browser, e, ymd) {
  let off = 0; let numRecords = null; let pagesForDay = 0;
  while (numRecords == null || off < numRecords) {
    let rec = readyReceipt(ymd, off); let attempts = 0;
    while (!rec) {
      while (Date.now() < e.pause_until && !stopping) await sleep(1000);
      if (stopping || e.state !== 'active') return 'requeue';
      attempts += 1;
      const r = await fetchPage(browser, e, ymd, off);
      if (r.failure !== 'proxy-connection') writeAtomic(p('receipts', ymd, off), JSON.stringify(r, null, 1));
      events.write(JSON.stringify({ at: r.captured_at, exit: e.name, ip: e.info?.ip, day: ymd, off, status: r.first_http_status, ready: r.ready, failure: r.failure, nav_error: r.nav_error, rows: r.rows, n: r.numRecords, ms: r.wall_ms, attempt: attempts, workers: e.active }) + '\n');
      if (r.ready) { rec = r; g.pages += 1; g.rows += r.rows; e.pages += 1; e.rows += r.rows; e.page_times.push(Date.now()); g.page_times.push({ at: Date.now() }); onReady(e); break; }
      if (r.failure === 'proxy-connection') { e.proxy_errors += 1; e.pause_until = Date.now() + 5 * MIN; logSwitch({ event: 'exit-proxy-error', exit: e.name, error: r.nav_error, out_until: new Date(e.pause_until).toISOString() }); return 'requeue'; }
      if (r.failure === 'http-429') e.http_429 += 1; else if (r.failure === 'http-403') e.http_403 += 1; else if (r.failure === 'no-frame' || r.failure === 'nav-error') e.no_frame += 1; else e.bad_page += 1;
      onRefusal(e, attempts);
      if (attempts >= MAX_ATTEMPTS) { writeAtomic(path.join(OUT, 'failed', `${ymd}.json`), JSON.stringify(r, null, 1)); g.failed_days.add(ymd); return 'failed'; }
      e.retries += 1;
    }
    numRecords = rec.numRecords; pagesForDay += 1; off += LIMIT;
    await sleep(500 + Math.random() * 1000);
  }
  writeAtomic(p('days', ymd), JSON.stringify({ day: ymd, numRecords, pages: pagesForDay, done_at: new Date().toISOString() }));
  try { fs.unlinkSync(path.join(OUT, 'failed', `${ymd}.json`)); } catch {}
  g.failed_days.delete(ymd); g.days += 1; if (g.page_times.length) g.page_times.at(-1).dayDone = true;
  return 'done';
}

const inFlight = new Set();
async function worker(e, i) {
  let browser = null; let used = 0;
  const close = async () => { if (browser) { await browser.close().catch(() => {}); browser = null; } };
  while (!stopping && (queue.length || inFlight.size)) {
    if (TRIAL_MIN && Date.now() - t0 > TRIAL_MIN * MIN) break;
    if (e.state !== 'active') { await close(); if (e.state === 'unverified' || (e.state === 'dropped' && e.dropped_reason !== 'failover')) { e.started = false; break; } await sleep(5000); continue; }
    if (i >= e.active || Date.now() < e.pause_until) { if (i >= e.active) await close(); await sleep(2000); continue; }
    if (!queue.length) { await sleep(2000); continue; }
    if (!browser || used >= 200) { await close(); browser = await launch(e.relay ? { proxy: { server: `socks5://${e.relay}.relays.mullvad.net:1080` } } : {}); used = 0; }
    const ymd = queue.shift(); inFlight.add(ymd);
    let res;
    try { res = await doDay(browser, e, ymd); } catch (err) { events.write(JSON.stringify({ at: new Date().toISOString(), exit: e.name, day: ymd, error: String(err).slice(0, 200) }) + '\n'); res = 'requeue'; await close(); }
    inFlight.delete(ymd);
    if (res === 'requeue') queue.unshift(ymd);
    used += 1;
  }
  await close();
}

// Failover supervisor: direct blocked -> one spare; probe direct every 30 min.
const workerPromises = [];
function startWorkers(e) { if (e.started) return; e.started = true; for (let i = 0; i < e.maxWorkers; i++) workerPromises.push(sleep(i * 2000).then(() => worker(e, i))); }
async function supervisor() {
  let lastProbe = 0; let lastFailoverTry = 0;
  while (!stopping && (queue.length || inFlight.size)) {
    await sleep(15000);
    if (TRIAL_MIN && Date.now() - t0 > TRIAL_MIN * MIN) return;
    const d = exits.get('direct');
    if (g.mode === 'normal' && d && d.state === 'active' && d.first_unresolved_refusal_at && Date.now() - d.first_unresolved_refusal_at > 10 * MIN && Date.now() - d.last_ready_at > 10 * MIN && Date.now() - lastFailoverTry > 30 * MIN) {
      lastFailoverTry = Date.now(); let switched = false;
      for (const def of SPARES) {
        const s = activate(def, 'failover: direct refused >10 min'); if (!s) continue;
        // A spare must return one ready Clerk page with the approved profile before the run
        // moves to it (measured 2026-11-26: Mullvad SOCKS exits clear the first challenge but
        // stall on a second in-app challenge and never get a data frame).
        const ymd = queue[0];
        const b = await launch({ proxy: { server: `socks5://${s.relay}.relays.mullvad.net:1080` } });
        const r = ymd ? await fetchPage(b, s, ymd, 0).catch((err) => ({ ready: false, failure: String(err) })) : { ready: false, failure: 'no-day' };
        await b.close().catch(() => {});
        logSwitch({ event: 'spare-probe', exit: s.name, ip: s.info.ip, day: ymd, ready: r.ready, failure: r.failure, status: r.first_http_status });
        if (!r.ready) { s.state = 'standby'; s.dropped_reason = 'spare probe failed'; continue; }
        if (r.ready) writeAtomic(p('receipts', ymd, 0), JSON.stringify(r, null, 1));
        switched = true;
        g.mode = 'failover'; g.failover = { spare: s.name, since: new Date().toISOString(), direct_last_ready: new Date(d.last_ready_at).toISOString() };
        for (const x of exits.values()) if (x !== s && x.state === 'active') { x.state = x.name === 'direct' ? 'standby' : 'dropped'; x.dropped_reason = 'failover'; }
        logSwitch({ event: 'failover', to: s.name, ip: s.info.ip }); s.state = 'active'; startWorkers(s); lastProbe = Date.now(); break;
      }
      if (!switched) logSwitch({ event: 'failover-unavailable', reason: 'no spare returned a ready Clerk page; staying on direct with backoff' });
    }
    if (g.mode === 'failover' && Date.now() - lastProbe > 30 * MIN) {
      lastProbe = Date.now(); const ymd = queue[0]; if (!ymd) continue;
      const info = checkExit(null); d.info = info;
      const b = await launch(); const r = await fetchPage(b, d, ymd, 0).catch((err) => ({ ready: false, failure: String(err) })); await b.close().catch(() => {});
      logSwitch({ event: 'direct-probe', day: ymd, ready: r.ready, failure: r.failure, status: r.first_http_status });
      if (r.ready) {
        const s = exits.get(g.failover.spare); s.state = 'standby'; s.dropped_reason = 'direct recovered';
        d.state = 'active'; d.first_unresolved_refusal_at = null; d.last_ready_at = Date.now(); d.pause_until = 0; d.backoff_ms = 30000;
        logSwitch({ event: 'failback', to: 'direct' }); g.mode = 'normal'; g.failover = null; startWorkers(d);
      }
    }
  }
}

writeProgress('starting');
for (const def of EXITS) { const e = activate(def, 'start'); if (e) startWorkers(e); }
const timer = setInterval(() => writeProgress(stopping ? 'stopping' : 'running'), 60000);
const sup = supervisor();
// Workers started later (failover/failback) are appended; wait until all have returned.
while (true) { const n = workerPromises.length; await Promise.all(workerPromises); if (workerPromises.length === n) break; }
stopping = true; await sup.catch(() => {});
clearInterval(timer);
const fin = writeProgress(stopping && (queue.length || inFlight.size) ? (TRIAL_MIN ? 'trial-ended' : 'stopped') : g.failed_days.size ? 'finished-with-failures' : 'finished');
console.log(JSON.stringify(fin));
events.end(); unlock();
