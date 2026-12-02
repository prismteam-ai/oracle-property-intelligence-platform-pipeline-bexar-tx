import { chromium } from "playwright-core";
const b = await chromium.connectOverCDP("http://127.0.0.1:9333");
const page = b.contexts()[0].pages().find(p => p.url().includes("sa.gov"));
for (const u of ["https://www.sa.gov/Directory/Departments/OCC/Archives-Records/Reference-Research/Search","https://www.sa.gov/Directory/Departments/OCC/Archives-Records/Reference-Research/Finding-Aids"]) {
  await page.waitForTimeout(12000);
  await page.goto(u, { waitUntil: "load" }); await page.waitForTimeout(3000);
  const t = (await page.locator("main, body").first().innerText()).replace(/\s+/g," ");
  console.log("==", u, "\n", t.slice(0,1500));
  const links = await page.locator("main a, .content a").evaluateAll(as => as.map(a => a.innerText.trim().replace(/\s+/g," ")+" -> "+a.href));
  console.log(links.filter(s=>!/sa\.gov\/(Community|Business|Government|Directory\/Departments\/OCC\/Birth)/.test(s)).slice(0,40).join("\n"));
}
process.exit(0);
