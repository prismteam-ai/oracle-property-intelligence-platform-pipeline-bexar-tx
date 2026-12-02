// Supervisor for the SmartGov rest run: one smartgov-capture.mjs worker (SG_GAP_MS=300),
// resume by skipping GUIDs that already have a receipt, stop (no restart) on a 403/405/429 or
// a bot challenge, pack + upload every 500 finished folders and at the end.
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
fs.mkdirSync(OUT, { recursive: true }); fs.mkdirSync(ST, { recursive: true });
const STATUS = `${ST}/status.json`, BATCHES = `${ST}/batches.json`, LOG = `${ST}/supervisor.log`;
const log = (m) => fs.appendFileSync(LOG, `${new Date().toISOString()} ${m}\n`);
const status = (o) => fs.writeFileSync(STATUS, JSON.stringify({ at: new Date().toISOString(), ...o }, null, 1));
const batches = fs.existsSync(BATCHES) ? JSON.parse(fs.readFileSync(BATCHES, "utf8")) : [];
const saveBatches = () => fs.writeFileSync(BATCHES, JSON.stringify(batches, null, 1));
const urlFor = Object.fromEntries(fs.readFileSync(URLS, "utf8").trim().split(/\r?\n/).map((l) => l.split("\t")));

const header = fs.readFileSync(SEED, "utf8").split(/\r?\n/)[0];
const seedRows = fs.readFileSync(SEED, "utf8").trim().split(/\r?\n/).slice(1);
const hasReceipt = (g) => fs.existsSync(path.join(OUT, g, "receipt.json"));
const receipt = (g) => JSON.parse(fs.readFileSync(path.join(OUT, g, "receipt.json"), "utf8"));
const packed = () => new Set(batches.flatMap((b) => b.guids));
const finishedUnpacked = () => { const p = packed(); return seedRows.map((r) => r.split(",")[0]).filter((g) => hasReceipt(g) && !p.has(g)); };

function upload(b) {
  if (b.pushed) return true;
  const url = urlFor[b.name];
  if (!url) { log(`no presigned URL for ${b.name}`); return false; }
  try {
    execFileSync("curl", ["-sS", "--fail", "--retry", "3", "-X", "PUT", "--upload-file", path.join(ST, b.name), url], { stdio: ["ignore", "ignore", "pipe"] });
  } catch (e) { log(`upload ${b.name} failed: ${String(e.stderr || e.message).replace(/https?:\/\/\S+/g, "<url>").slice(0, 200)}`); return false; }
  fs.appendFileSync(PUSHED, `${b.name}\t${b.sha256}\t${b.count}\n`);
  b.pushed = true; saveBatches(); log(`pushed ${b.name} ${b.count} ${b.sha256}`);
  return true;
}
function pack(guids) {
  if (!guids.length) return;
  const name = `sg-${String(batches.length + 1).padStart(5, "0")}.tar`;
  const file = path.join(ST, name);
  execFileSync("tar", ["czf", file, "-C", OUT, ...guids]);
  const sha256 = crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
  const b = { name, sha256, count: guids.length, guids, pushed: false };
  batches.push(b); saveBatches(); log(`packed ${name} ${guids.length}`);
  for (const x of batches) upload(x); // also retries any earlier failed upload
}
const isChallenge = (g) => {
  try { const html = zlib.gunzipSync(fs.readFileSync(path.join(OUT, g, "detail.html.gz"))).toString();
    return /Just a moment|Performing security verification|challenge-platform|cf-chl|captcha|Attention Required|Access denied/i.test(html); } catch { return false; }
};

// After a deliberate stop or finish, a supervisor restart must not resume capture.
try { const prev = JSON.parse(fs.readFileSync(STATUS, "utf8")); if (prev.state !== "running") { log(`previous state ${prev.state}; idling`); await new Promise(() => {}); } } catch {}
const t0 = Date.now();
const counts = { ok: 0, failed: 0, refusals: 0, challenges: 0 };
let stopReason = null; let lastGuid = null; let consecutiveBad = 0;

while (!stopReason) {
  const remaining = seedRows.filter((r) => !hasReceipt(r.split(",")[0]));
  if (!remaining.length) break;
  const runSeed = path.join(ST, "seed-run.csv");
  fs.writeFileSync(runSeed, [header, ...remaining].join("\n") + "\n");
  log(`starting capture: ${remaining.length} remaining`);
  const child = spawn("node", [`${W}/smartgov-capture.mjs`, runSeed, OUT], {
    env: { ...process.env, SG_GAP_MS: "300", PLAYWRIGHT_DIR: "/home/user/clerk",
      HS: "/home/user/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell" },
    stdio: ["ignore", "pipe", "pipe"] });
  child.stderr.on("data", (d) => fs.appendFileSync(`${ST}/capture.stderr.log`, d));
  const rl = readline.createInterface({ input: child.stdout });
  for await (const line of rl) {
    fs.appendFileSync(`${ST}/capture.log`, `${Date.now()} ${line}\n`);
    const [g, , st, ready] = line.split(" ");
    if (!/^[0-9a-f-]{36}$/.test(g)) continue;
    lastGuid = g; const s = +st;
    if ([403, 405, 429].includes(s)) { counts.refusals++; stopReason = `HTTP ${s} on ${g}`; break; }
    if (ready === "true" && s === 200) { counts.ok++; consecutiveBad = 0; }
    else if (isChallenge(g)) { counts.challenges++; stopReason = `bot challenge on ${g} (status ${st})`; break; }
    else { counts.failed++; consecutiveBad++; if (consecutiveBad >= 5) { stopReason = `5 consecutive not-ready records (last ${g}, status ${st})`; break; } }
    const fin = finishedUnpacked();
    if (fin.length >= BATCH) pack(fin.slice(0, BATCH));
    status({ state: "running", ...counts, elapsed_s: Math.round((Date.now() - t0) / 1000), rate_per_h: Math.round((counts.ok + counts.failed) / ((Date.now() - t0) / 3600e3)), last: g });
  }
  if (stopReason) { child.kill("SIGTERM"); }
  const code = await new Promise((r) => child.exitCode != null ? r(child.exitCode) : child.on("exit", r));
  log(`capture exited ${code}${stopReason ? ` (${stopReason})` : ""}`);
  if (!stopReason && code !== 0) {
    // crash (not a refusal): avoid a tight loop on a GUID that never writes a receipt
    if (code === 5) { stopReason = `capture exit 5 (refusal) after ${lastGuid}`; break; }
    await new Promise((r) => setTimeout(r, 30000));
  }
}
pack(finishedUnpacked());
for (const b of batches) upload(b);
const elapsed = (Date.now() - t0) / 1000;
status({ state: stopReason ? "stopped" : "finished", stop_reason: stopReason, ...counts, elapsed_s: Math.round(elapsed),
  rate_per_h: Math.round((counts.ok + counts.failed) / (elapsed / 3600)), unpushed: batches.filter((b) => !b.pushed).map((b) => b.name) });
log(`supervisor done: ${stopReason || "finished"}`);
// Keep the service from being restarted after a deliberate stop or finish.
await new Promise(() => {});
