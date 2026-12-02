// Feasibility pass: per city, one recent 35-day window, then probes going back by year (page 1 only).
import { mkdirSync, writeFileSync, appendFileSync, readFileSync, existsSync } from "node:fs";
import { attach, pickMgoTab, tabCensus } from "./lib.mjs";
import { CITIES, Pacer, searchWindow, slug, sha256, log } from "./mgo.mjs";

const DIR = "/Users/utkuozdil/bexar-data/mgo";
const OUT = `${DIR}/feasibility.json`;
const results = existsSync(OUT) ? JSON.parse(readFileSync(OUT, "utf8")) : {};
const addDays = (iso, n) => { const d = new Date(iso + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const RECENT = ["2026-10-26", "2026-11-29"];
const PROBE_YEARS = [2025, 2024, 2023, 2022, 2021, 2020, 2018, 2016, 2013, 2010, 2007, 2004, 2000];

const { context } = await attach();
log("tabs before", JSON.stringify(tabCensus(context)));
const page = await pickMgoTab(context);
const pacer = new Pacer({ floorMs: 20_000, jitterMs: 5_000, state: results._pacer });

async function probe(city, start, end) {
  const r = await searchWindow(page, pacer, city, start, end, { maxPages: 1 });
  results._pacer = pacer.toState();
  const dir = `${DIR}/raw-feasibility/${slug(city)}`; mkdirSync(dir, { recursive: true });
  for (const p of r.pages) {
    const f = `${dir}/${start}_${end}.json`;
    writeFileSync(f, p.text);
    appendFileSync(`${DIR}/raw-feasibility/receipts.jsonl`, JSON.stringify({ city, start, end, file: f, request: p.request, time_utc: p.timeUtc, status: p.status, sha256: sha256(p.text), row_count: p.rowCount, total_rows: p.body.data[0]?.totalRows ?? 0 }) + "\n");
  }
  const dates = (r.rows ?? []).map((x) => x.dateCreated).sort();
  const out = { start, end, outcome: r.outcome, reason: r.reason, totalRows: r.totalRows ?? null, page1Rows: r.rows?.length ?? 0, minCreated: dates[0] ?? null, maxCreated: dates.at(-1) ?? null, statuses: r.statuses, request: r.pages[0]?.request };
  log(city, start, end, r.outcome, "total", out.totalRows, r.reason ?? "");
  return out;
}

for (const city of Object.keys(CITIES)) {
  if (results[city]?.done) continue;
  const res = results[city] ?? { probes: [] };
  results[city] = res;
  const done = new Set(res.probes.map((p) => p.start));
  const run = async (s, e) => { if (done.has(s)) return res.probes.find((p) => p.start === s); const p = await probe(city, s, e); res.probes.push(p); writeFileSync(OUT, JSON.stringify(results, null, 1)); return p; };
  const recent = await run(...RECENT);
  if (recent.outcome === "gated") { res.gated = recent.reason; res.done = true; writeFileSync(OUT, JSON.stringify(results, null, 1)); continue; }
  if (recent.outcome !== "ok") {
    log(city, "recent window not ok, will retry on the next run:", recent.reason);
    res.probes = res.probes.filter((p) => p !== recent); writeFileSync(OUT, JSON.stringify(results, null, 1));
    continue;
  }
  if (recent.totalRows === 0) { res.done = true; continue; }
  for (const y of PROBE_YEARS) {
    const s = `${y}-01-01`;
    const p = await run(s, addDays(s, 34));
    if (p.outcome !== "ok") { res.probes = res.probes.filter((x) => x !== p); res.incomplete = true; break; }
    if (p.totalRows === 0) { res.firstEmptyProbe = s; break; }
    res.earliestNonEmptyProbe = s;
  }
  if (!res.incomplete) res.done = true; else delete res.incomplete;
  writeFileSync(OUT, JSON.stringify(results, null, 1));
}
results._pacer = pacer.toState();
writeFileSync(OUT, JSON.stringify(results, null, 1));
log("tabs after", JSON.stringify(tabCensus(context)));
log("feasibility done");
process.exit(0);
