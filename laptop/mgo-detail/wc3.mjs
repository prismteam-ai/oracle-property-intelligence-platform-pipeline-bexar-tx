import { attach } from "../mgo/lib.mjs";
import fs from "fs";
const { context } = await attach();
const p = context.pages().find(x => x.url().includes("windcrest-tx.gov"));
const u = process.argv[2];
await p.goto(u, { waitUntil: "domcontentloaded", timeout: 60000 });
await p.bringToFront();
console.log("waiting on", p.url());
for (let i = 0; i < 36; i++) {
  await p.waitForTimeout(5000);
  const t = await p.evaluate(() => document.body.innerText).catch(() => "");
  if (t.length > 400) {
    fs.writeFileSync("wc-" + u.split("/").pop() + ".txt", new Date().toISOString() + " " + p.url() + "\n" + t);
    console.log("GOT", t.length); console.log(t.split("\n").filter(l => /expir|closed|status|issued|final|void|withdraw|cancel|open/i.test(l)).slice(0, 30).join("\n")); process.exit(0);
  }
}
console.log("still challenged"); process.exit(0);
