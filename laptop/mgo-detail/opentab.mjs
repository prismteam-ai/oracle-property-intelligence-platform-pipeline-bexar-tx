import { attach } from "../mgo/lib.mjs";
const { context } = await attach();
const p = await context.newPage();
await p.goto(process.argv[2], { waitUntil: "domcontentloaded", timeout: 60000 }).catch(()=>{});
await p.bringToFront();
console.log("opened", p.url());
process.exit(0);
