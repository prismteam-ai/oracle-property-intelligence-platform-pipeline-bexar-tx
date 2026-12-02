// Set the session's current jurisdiction to Helotes via Home > State/Jurisdiction > Continue, then test search gate.
import { attach } from "./lib.mjs";
import { prepareCity } from "./mgo.mjs";
const { context } = await attach();
const p = context.pages().find((x) => /mgoconnect\.org\/cp\/home/.test(x.url()));
const pick = async (ph, txt) => {
  await p.locator(`p-select:has-text("${ph}"), p-dropdown:has-text("${ph}")`).first().click(); await p.waitForTimeout(1000);
  const f = p.locator(".p-select-overlay input, .p-dropdown-filter").first(); if (await f.count()) { await f.fill(txt); await p.waitForTimeout(800); }
  await p.locator("li[role=option]").filter({ hasText: new RegExp(`^\\s*${txt}\\s*$`) }).first().click(); await p.waitForTimeout(1500);
};
await pick("Select a State", "Texas");
await pick("Select a Jurisdiction", "Helotes");
await p.getByRole("button", { name: /Continue/ }).first().click(); await p.waitForTimeout(6000);
console.log("url", p.url());
await p.goto("https://www.mgoconnect.org/cp/search", { waitUntil: "domcontentloaded" }); await p.waitForTimeout(7000);
await prepareCity(p, "Helotes"); await p.waitForTimeout(3000);
console.log(JSON.stringify(await p.evaluate(() => ({
  current: (document.body.innerText.match(/Current Jurisdiction:\s*\n?\s*([^\n]+)/) || [])[1],
  gate: /Please associate a contractor license/i.test(document.body.innerText) }))));
process.exit(0);
