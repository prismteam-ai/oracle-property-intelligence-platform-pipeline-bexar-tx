// Read-only: open MGO custom-reports in a new tab, log api.mgoconnect.org calls, screenshot.
import { writeFileSync } from "node:fs";
import { attach } from "./lib.mjs";
const { context } = await attach();
const p = await context.newPage();
const calls = [];
p.on("response", async (r) => { if (/api\.mgoconnect\.org/.test(r.url())) { let t = ""; try { t = (await r.text()).slice(0, 600); } catch {} calls.push({ m: r.request().method(), url: r.url(), status: r.status(), body: r.request().postData()?.slice(0, 400), resp: t }); } });
await p.goto("https://www.mgoconnect.org/cp/custom-reports", { waitUntil: "domcontentloaded", timeout: 90000 });
await p.waitForTimeout(12000);
await p.screenshot({ path: "/Users/utkuozdil/code/inference-test/.amp/in/artifacts/mgo-reports.png", fullPage: true });
writeFileSync("/Users/utkuozdil/bexar-data/mgo/peek-report-calls.json", JSON.stringify(calls, null, 1));
console.log(calls.map((c) => `${c.m} ${c.status} ${c.url} ${c.body ?? ""}`).join("\n"));
console.log(p.url());
process.exit(0);
