import { chromium } from "playwright-core";
const b = await chromium.connectOverCDP("http://127.0.0.1:9333");
const page = b.contexts()[0].pages().find(p => p.url().includes("kirby.portal.iworq.net"));
await page.screenshot({ path: "/Users/utkuozdil/code/inference-test/.amp/in/artifacts/kirby-harvest.png" });
console.log("ok", page.url());
process.exit(0);
