import { attach, pickMgoTab } from "../mgo/lib.mjs";
const { context } = await attach();
let p = await pickMgoTab(context);
try { await p.reload({ waitUntil: "domcontentloaded", timeout: 60000 }); } catch (e) { console.log("reload failed", e.message); await p.close().catch(()=>{}); p = await pickMgoTab(context); }
await p.waitForTimeout(8000);
console.log(p.url(), (await p.evaluate(() => document.body.innerText.slice(0, 200))).replace(/\n+/g, " | "));
process.exit(0);
