import { attach, pickMgoTab, visibleChallenge, tabCensus } from "../mgo/lib.mjs";
const { context } = await attach();
const p = await pickMgoTab(context);
console.log(p.url(), await visibleChallenge(p), JSON.stringify(tabCensus(context)));
const t = await p.evaluate(() => document.body.innerText.slice(0, 300));
console.log(t.replace(/\n+/g, " | "));
process.exit(0);
