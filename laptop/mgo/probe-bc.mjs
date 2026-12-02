// One-window probe of a jurisdiction with a non-"Permit" project type. Usage: node probe-bc.mjs "<city>" "<type>" start end
import { writeFileSync } from "node:fs";
import { attach } from "./lib.mjs";
import { SEARCH_RE } from "./mgo.mjs";
const [city, ptype, start, end] = process.argv.slice(2);
const mdY = (iso) => { const [y, m, d] = iso.split("-"); return `${m}/${d}/${y}`; };
const { context } = await attach();
const p = context.pages().find((x) => /mgoconnect\.org\/cp\/search/.test(x.url()));
const pick = async (label, txt) => {
  const s = p.locator(`p-select:has(span[aria-label="${label}"])`).first();
  if ((await s.locator(`span[aria-label="${label}"]`).innerText()).trim() === txt) return;
  await s.click(); await p.waitForTimeout(1000);
  await p.locator(".p-select-overlay li[role=option]").filter({ hasText: new RegExp(`^\\s*${txt}\\s*$`) }).first().click(); await p.waitForTimeout(3000);
};
await pick("State", "Texas"); await pick("Jurisdiction", city); await pick("Project Type", ptype);
const ms = p.locator("p-multiselect:not([formcontrolname=selectedColumns])").first();
await ms.click(); await p.waitForTimeout(800);
const hdr = p.locator(".p-multiselect-overlay .p-multiselect-header .p-checkbox").first();
if (!(await hdr.evaluate((e) => e.classList.contains("p-checkbox-checked") || !!e.querySelector("input:checked")))) await hdr.click();
const statuses = await p.evaluate(() => [...document.querySelectorAll(".p-multiselect-overlay li[role=option]")].map((e) => e.innerText.trim()));
await p.keyboard.press("Escape");
for (const [ph, v] of [["Created After", start], ["Created Before", end]]) { const i = p.locator(`input[placeholder="${ph}"]`).first(); await i.click(); await i.fill(""); await i.pressSequentially(mdY(v), { delay: 50 }); await p.keyboard.press("Escape"); }
await p.waitForTimeout(800);
const btn = p.locator("button.mgo-primary-btn", { hasText: "Search" }).first();
const gate = (await p.evaluate(() => document.body.innerText.match(/Please associate[^\n]*/)))?.[0] ?? null;
if (await btn.isDisabled()) { console.log(JSON.stringify({ city, ptype, gated: gate, statuses })); process.exit(0); }
const respP = p.waitForResponse((r) => SEARCH_RE.test(r.url()) && r.request().method() === "POST", { timeout: 90000 });
await btn.click();
const r = await respP; const t = await r.text(); const b = JSON.parse(t);
writeFileSync(`probe-${city.replace(/\W+/g, "-")}-${start}.json`, t);
const counts = {}; for (const x of b.data ?? []) counts[x.projectStatus] = (counts[x.projectStatus] ?? 0) + 1;
console.log(JSON.stringify({ city, ptype, start, end, status: r.status(), total: b.data?.[0]?.totalRows ?? 0, counts, statuses, sample: (b.data ?? []).slice(0, 3).map((x) => [x.projectNumber, x.workType, x.projectName, x.projectAddress]) }));
process.exit(0);
