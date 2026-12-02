import { attach } from "../mgo/lib.mjs";
import fs from "fs";
const { context } = await attach();
const p = await context.newPage();
const hits = [];
p.on("response", async r => { const u = r.url(); if (u.includes("viewpointcloud.com")) { let b = ""; try { b = (await r.text()).slice(0, 600); } catch {} hits.push(`${r.status()} ${u}\n${b}`); } });
await p.goto(process.argv[2], { waitUntil: "domcontentloaded", timeout: 60000 });
await p.bringToFront();
for (let i = 0; i < 24; i++) { await p.waitForTimeout(5000); if (hits.some(h => /locations\/\d+|records\?/.test(h) && h.startsWith("200"))) break; }
const t = await p.evaluate(() => document.body.innerText.slice(0, 1500));
fs.writeFileSync("og-probe.txt", hits.join("\n\n") + "\n----\n" + t);
console.log(hits.map(h => h.split("\n")[0]).join("\n")); console.log("----"); console.log(t.replace(/\n+/g, " | ").slice(0, 800));
process.exit(0);
