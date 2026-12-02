import { chromium } from "playwright-core";
const b = await chromium.connectOverCDP("http://127.0.0.1:9333");
const page = b.contexts()[0].pages().find(p => p.url().includes("kirby.portal.iworq.net"));
const html = await page.content();
const i = html.indexOf("Search by");
console.log(html.length, html.slice(Math.max(0,i-300), i+2500).replace(/\s+/g," "));
const scripts = await page.$$eval("script[src]", s=>s.map(x=>x.src));
console.log(scripts.join("\n"));
