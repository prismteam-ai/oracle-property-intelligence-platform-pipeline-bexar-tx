// Read-only: list Project Type options for a jurisdiction.
import { attach } from "./lib.mjs";
const city = process.argv[2];
const { context } = await attach();
const p = context.pages().find((x) => /mgoconnect\.org\/cp\/search/.test(x.url()));
await p.keyboard.press("Escape");
const open = async (label) => { await p.locator(`p-select:has(span[aria-label="${label}"])`).first().click(); await p.waitForTimeout(1200); };
await open("Jurisdiction");
await p.locator(".p-select-overlay li[role=option]").filter({ hasText: new RegExp(`^\\s*${city}\\s*$`) }).first().click(); await p.waitForTimeout(3500);
await open("Project Type");
const opts = await p.evaluate(() => [...document.querySelectorAll(".p-select-overlay li[role=option]")].map((e) => e.innerText.trim()));
await p.keyboard.press("Escape");
console.log(city, JSON.stringify(opts));
process.exit(0);
