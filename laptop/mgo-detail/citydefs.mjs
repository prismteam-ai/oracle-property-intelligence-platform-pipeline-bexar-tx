import { attach } from "../mgo/lib.mjs";
import fs from "fs";
const urls = process.argv.slice(2);
const { context } = await attach();
const page = await context.newPage();
for (const u of urls) {
  try {
    await page.goto(u, { waitUntil: "domcontentloaded", timeout: 60000 });
    await page.waitForTimeout(8000);
    const t = await page.evaluate(() => document.body.innerText);
    const links = await page.$$eval("a", as => as.map(a => a.innerText.trim().slice(0,60) + " | " + a.href).filter(s => /permit|building|inspect|fee|ordinance|code|agenda|packet/i.test(s)).slice(0, 40));
    const f = "cap-" + u.replace(/[^a-z0-9]+/gi, "_").slice(0, 80) + ".txt";
    fs.writeFileSync(f, `${new Date().toISOString()} ${page.url()}\n${t}\n---LINKS---\n${links.join("\n")}`);
    const hits = t.split(/\n/).filter(l => /expire|closed|final|status|issued/i.test(l)).slice(0, 15);
    console.log("==", u, "->", page.url(), t.length, "\n", hits.join("\n"), "\nLINKS:\n", links.join("\n"));
  } catch (e) { console.log("ERR", u, e.message); }
}
await page.close();
process.exit(0);
