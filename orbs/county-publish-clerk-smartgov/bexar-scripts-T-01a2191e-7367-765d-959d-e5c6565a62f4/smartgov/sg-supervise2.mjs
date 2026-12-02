// Supervisor v2 for the SmartGov rest run (plan of 2026-11-26 20:03Z):
//  stage 0: wait until 20:15Z, then run one worker at SG_GAP_MS=1000.
//  On an HTTP 405: stop, wait 15 min, delete that GUID's folder, next stage at SG_GAP_MS=2000.
//  A further 405 (third overall, counting the 20:01Z one) stops for good. 403/429 or a bot
//  challenge stops for good. Skips GUIDs that already have a 200/ready receipt; non-ready
//  records get one more pass. Packs + uploads every 500 newly finished folders and at the end;
//  a GUID is repacked only if its receipt changed since it was packed.
import { spawn, execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import crypto from "node:crypto";
import readline from "node:readline";

const W = "/home/user/workspace";
const SEED = `${W}/sg-seed-rest.csv`, OUT = `${W}/sg-rest`, ST = `${W}/sg-rest-state`;
const URLS = `${W}/sg-put-urls.tsv`, PUSHED = `${W}/SG-PUSHED.txt`;
const BATCH = 500;
const STAGES = [{ gap: 1000, notBefore: Date.parse("2026-11-26T20:15:00Z") }, { gap: 2000, waitMs: 15 * 60e3 }];
const STATUS = `${ST}/status.json`, BATCHES = `${ST}/batches.json`, PLAN = `${ST}/plan.json`, LOG = `${ST}/supervisor.log`;
const log = (m) => fs.appendFileSync(LOG, `${new Date().toISOString()} ${m}\n`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const readJson = (f, d) => { try { return JSON.parse(fs.readFileSync(f, "utf8")); } catch { return d; } };
const plan = readJson(PLAN, { stage: 0, resume_at: null, refusals: [], totals: { ok: 0, failed: 0, refusals: 1, challenges: 0, prior_ok: 137 }, run_seconds: 0 });
const savePlan = () => fs.writeFileSync(PLAN, JSON.stringify(plan, null, 1));
const batches = readJson(BATCHES, []);
const saveBatches = () => fs.writeFileSync(BATCHES, JSON.stringify(batches, null, 1));
const urlFor = Object.fromEntries(fs.readFileSync(URLS, "utf8").trim().split(/\r?\n/).map((l) => l.split("\t")));
const status = (o) => fs.writeFileSync(STATUS, JSON.stringify({ at: new Date().toISOString(), stage: plan.stage, gap_ms: STAGES[plan.stage]?.gap ?? null,
  ...plan.totals, run_seconds: Math.round(plan.run_seconds), refusal_log: plan.refusals, pushed: batches.filter((b) => b.pushed).length,
  unpushed: batches.filter((b) => !b.pushed).map((b) => b.name), ...o }, null, 1));

const prev = readJson(STATUS, {});
if (["finished", "stopped-final"].includes(prev.state)) { log(`previous state ${prev.state}; idling`); await new Promise(() => {}); }

const header = fs.readFileSync(SEED, "utf8").split(/\r?\n/)[0];
const seedRows = fs.readFileSync(SEED, "utf8").trim().split(/\r?\n/).slice(1);
const guidOf = (r) => r.split(",")[0];
const receipt = (g) => readJson(path.join(OUT, g, "receipt.json"), null);
const isOk = (g) => { const r = receipt(g); return r && r.ready && r.http_status === 200; };
const packedAt = () => Object.assign({}, ...batches.map((b) => b.captured || {}));
const finishedUnpacked = () => { const p = packedAt(); return seedRows.map(guidOf).filter((g) => { const r = receipt(g); return r && r.captured_at !== p[g]; }); };

function upload(b) {
  if (b.pushed) return;
  const url = urlFor[b.name];
  if (!url) { log(`no presigned URL for ${b.name}`); return; }
  try { execFileSync("curl", ["-sS", "--fail", "--retry", "3", "-X", "PUT", "--upload-file", path.join(ST, b.name), url], { stdio: ["ignore", "ignore", "pipe"] }); }
  catch (e) { log(`upload ${b.name} failed: ${String(e.stderr || e.message).replace(/https?:\/\/\S+/g, "<url>").slice(0, 200)}`); return; }
  fs.appendFileSync(PUSHED, `${b.name}\t${b.sha256}\t${b.count}\n`);
  b.pushed = true; saveBatches(); log(`pushed ${b.name} ${b.count} ${b.sha256}`);
}
function pack(guids) {
  if (guids.length) {
    const name = `sg-${String(batches.length + 1).padStart(5, "0")}.tar`, file = path.join(ST, name);
    execFileSync("tar", ["czf", file, "-C", OUT, ...guids]);
    const sha256 = crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
    batches.push({ name, sha256, count: guids.length, guids, captured: Object.fromEntries(guids.map((g) => [g, receipt(g).captured_at])), pushed: false });
    saveBatches(); log(`packed ${name} ${guids.length}`);
  }
  for (const b of batches) upload(b);
}
const isChallenge = (g) => {
  try { const html = zlib.gunzipSync(fs.readFileSync(path.join(OUT, g, "detail.html.gz"))).toString();
    return /Just a moment|Performing security verification|challenge-platform|cf-chl|captcha|Attention Required|Access denied/i.test(html); } catch { return false; }
};

// One capture pass over GUIDs without an OK receipt. Returns { stop: null | {kind, guid, status} , code }.
async function runPass(gap) {
  const remaining = seedRows.filter((r) => !isOk(guidOf(r)));
  if (!remaining.length) return { stop: null, code: 0, empty: true };
  const runSeed = path.join(ST, "seed-run.csv");
  fs.writeFileSync(runSeed, [header, ...remaining].join("\n") + "\n");
  log(`starting capture: ${remaining.length} remaining, SG_GAP_MS=${gap}`);
  const t = Date.now();
  const child = spawn("node", [`${W}/smartgov-capture.mjs`, runSeed, OUT], {
    env: { ...process.env, SG_GAP_MS: String(gap), PLAYWRIGHT_DIR: "/home/user/clerk",
      HS: "/home/user/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell" },
    stdio: ["ignore", "pipe", "pipe"] });
  child.stderr.on("data", (d) => fs.appendFileSync(`${ST}/capture.stderr.log`, d));
  const exited = new Promise((r) => child.on("exit", r));
  let stop = null, consecutiveBad = 0;
  for await (const line of readline.createInterface({ input: child.stdout })) {
    fs.appendFileSync(`${ST}/capture.log`, `${Date.now()} ${line}\n`);
    const [g, , st, ready] = line.split(" ");
    if (!/^[0-9a-f-]{36}$/.test(g)) continue;
    const s = +st;
    if ([403, 405, 429].includes(s)) { plan.totals.refusals++; stop = { kind: `http-${s}`, guid: g, status: s, at: new Date().toISOString() }; break; }
    if (ready === "true" && s === 200) { plan.totals.ok++; consecutiveBad = 0; }
    else if (isChallenge(g)) { plan.totals.challenges++; stop = { kind: "challenge", guid: g, status: s, at: new Date().toISOString() }; break; }
    else { plan.totals.failed++; if (++consecutiveBad >= 5) { stop = { kind: "5-not-ready", guid: g, status: s, at: new Date().toISOString() }; break; } }
    const fin = finishedUnpacked(); if (fin.length >= BATCH) pack(fin.slice(0, BATCH));
    plan.run_seconds += 0; savePlan();
    status({ state: "running", last: g, pass_elapsed_s: Math.round((Date.now() - t) / 1000) });
  }
  if (stop) child.kill("SIGTERM");
  const code = child.exitCode ?? await exited;
  plan.run_seconds += (Date.now() - t) / 1000; savePlan();
  log(`capture exited ${code}${stop ? ` (${stop.kind} on ${stop.guid})` : ""}`);
  return { stop, code };
}

let final = null;
while (!final) {
  const st = STAGES[plan.stage];
  if (!plan.resume_at) { plan.resume_at = new Date(st.notBefore ?? Date.now()).toISOString(); savePlan(); }
  const until = Date.parse(plan.resume_at);
  if (Date.now() < until) { status({ state: "waiting", resume_at: plan.resume_at }); log(`waiting until ${plan.resume_at}`); await sleep(until - Date.now()); }
  // Delete folders of refused GUIDs so they are retried.
  for (const r of plan.refusals) if (r.kind === "http-405" && !r.deleted) { fs.rmSync(path.join(OUT, r.guid), { recursive: true, force: true }); r.deleted = true; log(`deleted ${r.guid} for retry`); }
  savePlan();
  let passes = 0, res;
  do { res = await runPass(st.gap); passes++; if (!res.stop && res.code !== 0 && res.code !== 5) await sleep(30000); }
  while (!res.stop && !res.empty && passes < 2 + (res.code !== 0 ? 1 : 0));
  if (!res.stop) { final = { state: "finished" }; break; }
  plan.refusals.push(res.stop); savePlan();
  if (res.stop.kind === "http-405" && plan.stage + 1 < STAGES.length) {
    plan.stage += 1; plan.resume_at = new Date(Date.now() + STAGES[plan.stage].waitMs).toISOString(); savePlan();
    log(`405 -> stage ${plan.stage} (gap ${STAGES[plan.stage].gap}) at ${plan.resume_at}`);
    continue;
  }
  final = { state: "stopped-final", stop_reason: `${res.stop.kind} on ${res.stop.guid} at ${res.stop.at}` };
}
pack(finishedUnpacked());
const ok = seedRows.filter((r) => isOk(guidOf(r))).length;
status({ ...final, seed_total: seedRows.length, seed_ok_on_disk: ok, seed_missing: seedRows.length - ok,
  rate_per_h: plan.run_seconds ? Math.round((plan.totals.ok + plan.totals.failed) / (plan.run_seconds / 3600)) : null });
log(`supervisor done: ${final.state} ${final.stop_reason || ""}`);
await new Promise(() => {});
