import { chromium } from "playwright-core";
const b = await chromium.connectOverCDP("http://127.0.0.1:9333");
const p = b.contexts()[0].pages().find(p => p.url().includes("documents-on-demand"));
console.log((await p.locator("body").innerText()).replace(/\s+/g," ").slice(0,600));
process.exit(0);
