import { attach } from "../mgo/lib.mjs";
import fs from "fs";
const { context } = await attach();
const p = context.pages().find(x => x.url().includes("countyofbexartx")) || await context.newPage();
const out = [];
for (const id of process.argv.slice(2)) {
  let loc = null, rec = null;
  const h = async r => { const u = r.url(); if (u.includes(`/locations/${id}`) && !u.includes("records")) loc = `${r.status()} ${(await r.text().catch(()=> "")).slice(0, 300)}`; if (u.includes(`locationID=${id}`)) rec = `${r.status()} ${(await r.text().catch(()=> "")).slice(0, 400)}`; };
  p.on("response", h);
  await p.goto(`https://countyofbexartx.portal.opengov.com/locations/${id}`, { waitUntil: "domcontentloaded", timeout: 60000 });
  for (let i = 0; i < 10 && !(loc && rec); i++) await p.waitForTimeout(1500);
  p.off("response", h);
  out.push(`${id}\n LOC ${loc}\n REC ${rec}`);
  console.log(id, "|", (loc||"").slice(0, 160), "|", (rec||"").slice(0, 120));
  await p.waitForTimeout(3000);
}
fs.appendFileSync("og-ids.txt", out.join("\n") + "\n");
process.exit(0);
