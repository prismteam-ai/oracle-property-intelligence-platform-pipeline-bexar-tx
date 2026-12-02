import { chromium } from "playwright-core";
const b = await chromium.connectOverCDP("http://127.0.0.1:9333");
const page = b.contexts()[0].pages().find(p => p.url().includes("sa.gov"));
const links = await page.locator("a").evaluateAll(as => as.map(a => a.innerText.trim().replace(/\s+/g," ")+" -> "+a.href).filter(s=>/\.pdf|finding|aid/i.test(s)));
console.log(links.join("\n"));
process.exit(0);
