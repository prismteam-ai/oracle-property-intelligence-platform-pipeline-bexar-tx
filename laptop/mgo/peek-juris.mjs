// Read-only: list every Texas jurisdiction in the MGO search dropdown.
import { attach } from "./lib.mjs";
const { context } = await attach();
const p = context.pages().find((x) => /mgoconnect\.org\/cp\/search/.test(x.url()));
const sel = p.locator('p-select:has(span[aria-label="Jurisdiction"])').first();
await sel.click(); await p.waitForTimeout(1500);
const opts = await p.evaluate(() => [...document.querySelectorAll(".p-select-overlay li[role=option]")].map((e) => e.innerText.trim()));
await p.keyboard.press("Escape");
console.log(opts.length); console.log(opts.join(" | "));
process.exit(0);
