import { attach, tabCensus } from "../mgo/lib.mjs";
const { context } = await attach();
for (const p of context.pages()) { const u = p.url(); if (/countyofbexartx|windcrest-tx\.gov/.test(u)) { console.log("closing", u.slice(0, 90)); await p.close(); } }
console.log(JSON.stringify(tabCensus(context)));
process.exit(0);
