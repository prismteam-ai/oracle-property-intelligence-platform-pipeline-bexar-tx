// MGO Connect permit harvest: one city at a time, oldest 35-day window to newest, one worker,
// driving the portal's own search UI in the operator's real Chrome (CDP, contexts()[0], one MGO tab).
// Every search-projects response is saved byte-for-byte with a receipt. Resumable via state.json.
import { mkdirSync, writeFileSync, appendFileSync, readFileSync, existsSync, renameSync } from "node:fs";
import { attach, pickMgoTab, tabCensus } from "./lib.mjs";
import { CITIES, Pacer, searchWindow, slug, sha256, log, notifyOperator } from "./mgo.mjs";

const DIR = "/Users/utkuozdil/bexar-data/mgo";
const STATE = `${DIR}/state.json`;
const RECEIPTS = `${DIR}/receipts.jsonl`;
const PLAN = JSON.parse(readFileSync(`${DIR}/harvest-plan.json`, "utf8")); // [{city, start}] in order
const WINDOW_DAYS = 35;

const addDays = (iso, n) => { const d = new Date(iso + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const save = (s) => { writeFileSync(`${STATE}.tmp`, JSON.stringify(s, null, 1)); renameSync(`${STATE}.tmp`, STATE); };

// Windows are [start, start+34] (35 calendar days, both ends inclusive: verified that rows created
// on the "Created Before" date are returned), so the next window starts the day after.
function windowsFor(start) {
  const out = []; let s = start;
  while (s <= END) { const e = addDays(s, WINDOW_DAYS - 1); out.push([s, e > END ? END : e]); if (e >= END) break; s = addDays(e, 1); }
  return out;
}

let stopping = false;
for (const sig of ["SIGTERM", "SIGINT"]) process.on(sig, () => { stopping = true; log(`${sig}: stopping after the current window`); });

const state = existsSync(STATE) ? JSON.parse(readFileSync(STATE, "utf8")) : { cities: {}, startedAt: new Date().toISOString() };
// The end date is fixed at first start so window boundaries (and the cursor) stay stable across resumes.
state.end ??= process.env.HARVEST_END ?? new Date().toISOString().slice(0, 10);
const END = state.end;
const pacer = new Pacer({ floorMs: 20_000, jitterMs: 5_000, state: state.pacer });
const totalWindows = PLAN.reduce((n, p) => n + windowsFor(p.start).length, 0);
const doneWindows = () => Object.values(state.cities).reduce((n, c) => n + (c.windowsDone ?? 0), 0);
const runStart = Date.now(); const runStartDone = doneWindows();

const { context } = await attach();
log("tabs before", JSON.stringify(tabCensus(context)), "plan", PLAN.map((p) => `${p.city}@${p.start}`).join(", "), "end", END, "windows", totalWindows);
const page = await pickMgoTab(context);

outer: for (const { city, start } of PLAN) {
  const cs = (state.cities[city] ??= { cursor: 0, windowsDone: 0, rows: 0, redo: [], gated: null, done: false });
  if (cs.done) continue;
  const wins = windowsFor(start);
  const dir = `${DIR}/raw/${slug(city)}`; mkdirSync(dir, { recursive: true });
  const queue = [...wins.slice(cs.cursor).map((w, i) => ({ w, idx: cs.cursor + i })), ...cs.redo.map((w) => ({ w, idx: null, redo: true }))];
  cs.redo = [];
  for (const { w: [s, e], idx, redo } of queue) {
    if (stopping || pacer.paused) break outer;
    const r = await searchWindow(page, pacer, city, s, e);
    state.pacer = pacer.toState();
    if (r.outcome === "gated") { cs.gated = r.reason; cs.done = true; log(city, "gated:", r.reason); save(state); continue outer; }
    if (r.outcome !== "ok") {
      log(city, s, e, "REDO", r.reason);
      if (!redo) cs.redo.push([s, e]); else (cs.failed ??= []).push([s, e]);
    } else {
      r.pages.forEach((p, i) => {
        const f = `${dir}/${s}_${e}${i ? `.p${i + 1}` : ""}.json`;
        writeFileSync(f, p.text);
        appendFileSync(RECEIPTS, JSON.stringify({
          city, jurisdiction_id: CITIES[city], window_start: s, window_end: e, page: i + 1, file: f,
          request: p.request, time_utc: p.timeUtc, status: p.status, sha256: sha256(p.text), bytes: Buffer.byteLength(p.text),
          row_count: p.rowCount, total_rows: p.body.data[0]?.totalRows ?? 0,
        }) + "\n");
      });
      const short = r.rows.length < r.totalRows;
      cs.rows += r.rows.length;
      if (short) (cs.short ??= []).push([s, e, r.rows.length, r.totalRows]);
      const doneNow = doneWindows() + 1 - runStartDone;
      const secPerWin = (Date.now() - runStart) / 1000 / doneNow;
      const remaining = totalWindows - (doneWindows() + 1);
      log(`${city} ${s}..${e} rows ${r.rows.length}/${r.totalRows} pages ${r.pages.length}${short ? " SHORT" : ""} | city rows ${cs.rows} | gap ${Math.round(pacer.gapMs / 1000)}s | ${secPerWin.toFixed(1)} s/window | windows ${doneWindows() + 1}/${totalWindows} | ETA ${new Date(Date.now() + remaining * secPerWin * 1000).toISOString()}`);
    }
    if (!redo) cs.cursor = idx + 1;
    cs.windowsDone = (cs.windowsDone ?? 0) + (r.outcome === "ok" ? 1 : 0);
    save(state);
  }
  if (!stopping && !pacer.paused) {
    if (cs.redo.length) continue; // left for the next run's redo pass
    cs.done = true; log(city, "done, rows", cs.rows); save(state);
  }
}
state.pacer = pacer.toState();
save(state);
if (pacer.paused) { notifyOperator("MGO harvest paused", "Repeated blocks/errors; check harvest.log"); log("paused after repeated blocks: operator must review, then clear state.pacer.paused and restart"); }
log(stopping ? "stopped cleanly" : pacer.paused ? "paused" : "harvest finished", "tabs", JSON.stringify(tabCensus(context)));
process.exit(0);
