// MGO Connect search, driven through the portal's own UI in the operator's real Chrome.
// Captures the page's own POST /api/v3/cp/project/search-projects responses as provenance.
// Never solves a challenge, never types credentials; pauses and notifies instead.
import { createHash } from "node:crypto";
import { execFile } from "node:child_process";
import { visibleChallenge } from "./lib.mjs";

export const SEARCH_RE = /api\.mgoconnect\.org\/api\/v3\/cp\/project\/search-projects(\?|$)/;
export const CITIES = {
  "Live Oak": 418, "Helotes": 159, "Alamo Heights": 415, "Leon Valley": 216, "Shavano Park": 246,
  "Terrell Hills": 280, "Olmos Park": 139, "Hill Country Village": 421, "Windcrest": 154, "Cibolo": 420,
};
export const slug = (c) => c.toLowerCase().replace(/[^a-z0-9]+/g, "-");
export const sha256 = (s) => createHash("sha256").update(s).digest("hex");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export const log = (...a) => console.log(`[${new Date().toISOString()}]`, ...a);

export function notifyOperator(title, body) {
  execFile("osascript", ["-e", `display notification ${JSON.stringify(body)} with title ${JSON.stringify(title)}`], () => {});
}

export class Pacer {
  constructor({ floorMs = 20_000, jitterMs = 5_000, startMs, afterBlockMs, cooldownMs = 15 * 60_000,
                speedUpEvery = 25, speedUpByMs = 1_000, maxHardBlocks = 3, state = {} }) {
    Object.assign(this, { floorMs, jitterMs, afterBlockMs: afterBlockMs ?? floorMs + 15_000, cooldownMs,
      speedUpEvery, speedUpByMs, maxHardBlocks });
    this.gapMs = Math.max(state.gapMs ?? startMs ?? floorMs, floorMs);
    this.clean = state.clean ?? 0; this.hardBlocks = state.hardBlocks ?? 0; this.paused = state.paused ?? false;
    this.lastDoneAt = state.lastDoneAt ?? 0; this.slowMs = 30_000;
  }
  async wait() {
    if (this.paused) throw new Error("pacer paused after repeated blocks: operator must resume");
    const due = this.lastDoneAt + this.gapMs + Math.random() * this.jitterMs;
    if (Date.now() < due) await sleep(due - Date.now());
  }
  async done(status, elapsedMs = 0) {
    this.lastDoneAt = Date.now();
    const hard = status === 0 || status === 403 || status === 429 || status >= 500;
    if (!hard) {
      this.hardBlocks = 0;
      if (elapsedMs > this.slowMs) { this.gapMs = Math.max(this.gapMs, this.afterBlockMs); log(`slow response ${elapsedMs} ms: gap -> ${this.gapMs} ms`); return; }
      if (++this.clean % this.speedUpEvery === 0) this.gapMs = Math.max(this.floorMs, this.gapMs - this.speedUpByMs);
      return;
    }
    this.clean = 0; this.hardBlocks += 1;
    this.gapMs = Math.max(this.gapMs + 10_000, this.afterBlockMs);
    if (this.hardBlocks >= this.maxHardBlocks) { this.paused = true; notifyOperator("MGO harvest paused", `${this.hardBlocks} blocks/errors in a row (last ${status}). Harvest paused.`); return; }
    log(`status ${status}: cooling down ${this.cooldownMs / 60_000} min, gap -> ${this.gapMs} ms`);
    await sleep(this.cooldownMs);
  }
  toState() { return { gapMs: this.gapMs, clean: this.clean, hardBlocks: this.hardBlocks, paused: this.paused, lastDoneAt: this.lastDoneAt }; }
}

/** Stop and wait for the operator on a challenge or a lost login. Never clicks or reloads. */
export async function waitForHuman(page, { timeoutMs = 6 * 3600_000, pollMs = 5_000 } = {}) {
  const problem = async () => {
    if (/\/cp\/login/.test(page.url())) return "login";
    return visibleChallenge(page);
  };
  let kind = await problem();
  if (!kind) return true;
  if (kind === "cloudflare-wait") { await page.waitForTimeout(15_000); kind = await problem(); if (!kind) return true; }
  await page.bringToFront().catch(() => {});
  const msg = kind === "login"
    ? "MGO session logged out. Please log in at https://www.mgoconnect.org/cp/login in the Chrome-harvest window; the harvest is waiting."
    : `${kind} in the MGO tab. Please complete it by hand; the harvest is waiting.`;
  notifyOperator("MGO: action needed", msg);
  log(`waiting for operator (${kind})`);
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    await page.waitForTimeout(pollMs);
    if (!(await problem())) { log("operator action done, continuing"); return true; }
  }
  return false;
}

const mdY = (iso) => { const [y, m, d] = iso.split("-"); return `${m}/${d}/${y}`; };

async function pickSelect(page, ariaLabel, optionText) {
  const sel = page.locator(`p-select:has(span[aria-label="${ariaLabel}"])`).first();
  const cur = (await sel.locator(`span[aria-label="${ariaLabel}"]`).innerText()).trim();
  if (cur === optionText) return false;
  await sel.click(); await page.waitForTimeout(600);
  await page.locator(".p-select-overlay li[role=option]", { hasText: optionText }).filter({ hasText: new RegExp(`^\\s*${optionText.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*$`) }).first().click();
  await page.waitForTimeout(3_000);
  const now = (await sel.locator(`span[aria-label="${ariaLabel}"]`).innerText()).trim();
  if (now !== optionText) throw new Error(`${ariaLabel}: wanted ${optionText}, got ${now}`);
  return true;
}

async function selectAllStatuses(page) {
  const ms = page.locator("p-multiselect:not([formcontrolname=selectedColumns])").first();
  await ms.click(); await page.waitForTimeout(800);
  const hdr = page.locator(".p-multiselect-overlay .p-multiselect-header .p-checkbox").first();
  const checked = await hdr.evaluate((e) => e.classList.contains("p-checkbox-checked") || !!e.querySelector("input:checked"));
  if (!checked) await hdr.click();
  const opts = await page.evaluate(() => [...document.querySelectorAll(".p-multiselect-overlay li[role=option]")].map((e) => e.innerText.trim()));
  await page.waitForTimeout(400); await page.keyboard.press("Escape"); await page.waitForTimeout(400);
  return opts;
}

async function fillDate(page, label, iso) {
  const i = page.locator(`input[placeholder="${label}"]`).first();
  await i.click(); await i.fill(""); await i.pressSequentially(mdY(iso), { delay: 50 });
  await page.keyboard.press("Escape");
}

/** Make sure the search page is showing the right state/jurisdiction/project type. */
export async function prepareCity(page, city) {
  if (!/\/cp\/search/.test(page.url())) {
    await page.goto("https://www.mgoconnect.org/cp/search", { waitUntil: "domcontentloaded", timeout: 90_000 });
    await page.waitForTimeout(6_000);
  }
  await pickSelect(page, "State", "Texas");
  await pickSelect(page, "Jurisdiction", city);
  await pickSelect(page, "Project Type", "Permit");
}

async function captureOne(page, trigger, timeoutMs = 120_000) {
  const t0 = Date.now();
  let sent = null, failed = null;
  const onReq = (q) => { if (SEARCH_RE.test(q.url()) && q.method() === "POST") sent = q.postData() ?? ""; };
  const onFail = (q) => { if (SEARCH_RE.test(q.url())) failed = q.failure()?.errorText ?? "failed"; };
  page.on("request", onReq); page.on("requestfailed", onFail);
  const toasts = [];
  const toastPoll = setInterval(() => page.evaluate(() => [...document.querySelectorAll(".p-toast-message")].map((e) => e.innerText.trim())).then((t) => t.forEach((x) => toasts.includes(x) || toasts.push(x))).catch(() => {}), 1_000);
  const respP = page.waitForResponse((r) => SEARCH_RE.test(r.url()) && r.request().method() === "POST", { timeout: timeoutMs });
  await trigger();
  // No request within 15 s means the UI refused to search (validation toast): not a server failure.
  const quick = await Promise.race([respP.then(() => "resp", () => "timeout"), new Promise((r) => setTimeout(() => r(sent === null ? "nosend" : "wait"), 15_000))]);
  const resp = quick === "nosend" && sent === null ? null : await respP.catch(() => null);
  clearInterval(toastPoll); page.off("request", onReq); page.off("requestfailed", onFail);
  if (!resp) {
    if (sent === null) return { status: -1, uiRefused: true, toasts, elapsedMs: Date.now() - t0 };
    return { status: 0, sentBody: sent, failed, toasts, elapsedMs: Date.now() - t0 };
  }
  const req = resp.request();
  const text = await resp.text().catch(() => "");
  let body = null; try { body = JSON.parse(text); } catch {}
  return {
    status: resp.status(), elapsedMs: Date.now() - t0, timeUtc: new Date().toISOString(),
    request: { method: req.method(), url: req.url(), body: req.postData() ?? null },
    text, body,
  };
}

/**
 * One date window for the currently selected city: fill, search, page through.
 * Returns { outcome: "ok"|"redo", pages: [...], rows, totalRows }.
 */
export async function searchWindow(page, pacer, city, start, end, { maxPages = Infinity } = {}) {
  if (!(await waitForHuman(page))) return { outcome: "redo", reason: "operator timeout", pages: [] };
  await prepareCity(page, city);
  const statuses = await selectAllStatuses(page);
  await fillDate(page, "Created After", start);
  await fillDate(page, "Created Before", end);
  await page.waitForTimeout(500);
  const btn = page.locator("button.mgo-primary-btn", { hasText: "Search" }).first();
  if (await btn.isDisabled()) {
    const text = await page.evaluate(() => document.body.innerText);
    const m = text.match(/Please associate[^\n]*|[^\n]*(license|not authorized|permission)[^\n]*to search[^\n]*/i);
    return { outcome: "gated", reason: m ? m[0].trim() : "Search button disabled", pages: [], statuses };
  }
  const pages = [];
  let rows = [];
  let total = null;
  for (let pageNo = 0; ; pageNo++) {
    if (!(await waitForHuman(page))) return { outcome: "redo", reason: "operator timeout", pages, statuses };
    await pacer.wait();
    const trigger = pageNo === 0
      ? () => page.locator("button.mgo-primary-btn", { hasText: "Search" }).first().click()
      : () => page.locator("button.p-paginator-next").first().click();
    const hit = await captureOne(page, trigger);
    if (hit.status !== -1) await pacer.done(hit.status, hit.elapsedMs);
    if (hit.status !== 200 || !hit.body || hit.body.status !== "success" || !Array.isArray(hit.body.data)) {
      const challenge = await visibleChallenge(page);
      const why = hit.uiRefused ? "UI sent no request" : hit.status === 0 ? `no response in ${Math.round(hit.elapsedMs / 1000)} s (sent ${hit.sentBody}; ${hit.failed ?? "not failed"})` : `status ${hit.status}`;
      return { outcome: "redo", reason: `${why} ${hit.body?.message ?? ""} ${challenge ?? ""} toasts=${JSON.stringify(hit.toasts ?? [])}`.trim(), pages, statuses };
    }
    const data = hit.body.data;
    pages.push({ ...hit, rowCount: data.length });
    rows = rows.concat(data);
    total = data[0]?.totalRows ?? (pageNo === 0 ? 0 : total);
    const reqBody = JSON.parse(hit.request.body || "{}");
    if (reqBody.filters?.CREATEDATEAFTER !== start || reqBody.filters?.CREATEDBEFORE !== end || reqBody.filters?.JURISDICTIONID !== CITIES[city]
        || reqBody.filters?.PROJECTTYPEID !== 3 || reqBody.OffSet !== pageNo * (reqBody.Rows ?? 100)) {
      return { outcome: "redo", reason: `request filters do not match window: ${hit.request.body}`, pages, statuses };
    }
    if (rows.length >= (total ?? 0) || data.length === 0 || pageNo + 1 >= maxPages) break;
    const nextDisabled = await page.locator("button.p-paginator-next").first().evaluate((e) => e.classList.contains("p-disabled") || e.disabled);
    if (nextDisabled) break;
  }
  return { outcome: "ok", pages, rows, totalRows: total ?? 0, statuses };
}
