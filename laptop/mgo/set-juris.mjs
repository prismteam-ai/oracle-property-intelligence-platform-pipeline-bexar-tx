// Set the MGO session's Current Jurisdiction (Home > State/Jurisdiction > Continue). Usage: node set-juris.mjs "<city>"
import { attach } from "./lib.mjs";
const city = process.argv[2];
const { context } = await attach();
const p = context.pages().find((x) => /mgoconnect\.org\/cp\//.test(x.url()));
await p.goto("https://www.mgoconnect.org/cp/home", { waitUntil: "domcontentloaded" }); await p.waitForTimeout(6000);
const pick = async (ph, txt) => {
  await p.locator(`p-select:has-text("${ph}"), p-dropdown:has-text("${ph}")`).first().click(); await p.waitForTimeout(1000);
  const f = p.locator(".p-select-overlay input, .p-dropdown-filter").first(); if (await f.count()) { await f.fill(txt); await p.waitForTimeout(800); }
  await p.locator("li[role=option]").filter({ hasText: new RegExp(`^\\s*${txt}\\s*$`) }).first().click(); await p.waitForTimeout(1500);
};
await pick("Select a State", "Texas");
await pick("Select a Jurisdiction", city);
await p.getByRole("button", { name: /Continue/ }).first().click(); await p.waitForTimeout(6000);
await p.goto("https://www.mgoconnect.org/cp/search", { waitUntil: "domcontentloaded" }); await p.waitForTimeout(7000);
console.log("current", await p.evaluate(() => (document.body.innerText.match(/Current Jurisdiction:\s*\n?\s*([^\n]+)/) || [])[1]));
process.exit(0);
