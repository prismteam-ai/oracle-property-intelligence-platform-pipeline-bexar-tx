import { attach } from "../mgo/lib.mjs";
const { context } = await attach();
let p = context.pages().find(x => x.url().includes("windcrest-tx.gov"));
if (!p) { p = await context.newPage(); await p.goto("https://www.windcrest-tx.gov/137/Building-Services", { waitUntil: "domcontentloaded", timeout: 60000 }).catch(()=>{}); }
await p.bringToFront();
const t = await p.evaluate(() => document.body.innerText.slice(0, 200)).catch(()=> "");
console.log(p.url(), "|", t.replace(/\n+/g, " | "));
process.exit(0);
