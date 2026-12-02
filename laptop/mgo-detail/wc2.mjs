import { attach } from "../mgo/lib.mjs";
import fs from "fs";
const { context } = await attach();
const p = context.pages().find(x => x.url().includes("windcrest-tx.gov"));
for (const u of process.argv.slice(2)) {
  await p.waitForTimeout(8000);
  if (u.includes("DocumentCenter")) {
    const r = await context.request.get(u, { timeout: 60000 }); const b = await r.body();
    const f = "wcdoc-" + u.split("/")[5] + ".pdf"; fs.writeFileSync(f, b); console.log("PDF", r.status(), b.length, r.headers()["content-type"], f); continue;
  }
  await p.goto(u, { waitUntil: "domcontentloaded", timeout: 60000 }); await p.waitForTimeout(6000);
  const t = await p.evaluate(() => document.body.innerText);
  fs.writeFileSync("wc-" + u.split("/").pop() + ".txt", new Date().toISOString() + " " + u + "\n" + t);
  console.log("==", u, t.length); console.log(t.split("\n").filter(l => /expir|closed|status|issued|final|void|withdraw|cancel/i.test(l)).slice(0, 25).join("\n"));
}
process.exit(0);
