import { attach } from "../mgo/lib.mjs";
import fs from "fs";
const { context } = await attach();
const p = context.pages().find(x => x.url().includes("windcrest-tx.gov"));
const urls = ["https://www.windcrest-tx.gov/137/Building-Services", "https://www.windcrest-tx.gov/419/Permit-Fees"];
for (const u of urls) {
  await p.goto(u, { waitUntil: "domcontentloaded", timeout: 60000 }); await p.waitForTimeout(5000);
  const t = await p.evaluate(() => document.body.innerText);
  const links = await p.$$eval("a", as => as.map(a => (a.innerText.trim().slice(0,70)) + " | " + a.href).filter(s => /permit|mgo|mygov|build|inspect|fee|ordinance|code|faq|guide|DocumentCenter/i.test(s)));
  fs.writeFileSync("wc-" + u.split("/").pop() + ".txt", new Date().toISOString() + " " + u + "\n" + t + "\n---\n" + links.join("\n"));
  console.log("==", u, t.length);
  console.log(t.split("\n").filter(l => /expir|closed|status|issued|final|void|withdraw|open|mgo|mygovernment/i.test(l)).slice(0, 25).join("\n"));
  console.log("LINKS:\n" + [...new Set(links)].slice(0, 40).join("\n"));
}
process.exit(0);
