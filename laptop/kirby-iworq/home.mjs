import { chromium } from "playwright-core";
const b = await chromium.connectOverCDP("http://127.0.0.1:9333");
const page = b.contexts()[0].pages().find(p => p.url().includes("kirby.portal.iworq.net"));
await page.waitForTimeout(25000);
await page.goto("https://kirby.portal.iworq.net/KIRBYTX/", { waitUntil: "load" });
await page.waitForTimeout(3000);
const links = await page.locator("a").evaluateAll(as => as.map(a => a.innerText.trim().replace(/\s+/g," ") + " -> " + a.href).filter(s => /iworq/.test(s)));
console.log(links.join("\n"));
process.exit(0);
