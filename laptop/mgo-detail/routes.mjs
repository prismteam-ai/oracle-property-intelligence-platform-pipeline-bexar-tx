import { attach, pickMgoTab } from "../mgo/lib.mjs";
const { context } = await attach();
const page = await pickMgoTab(context);
const r = await page.evaluate(async () => {
  const srcs = [...document.scripts].map(s => s.src).filter(Boolean);
  const out = { srcs, hits: [] };
  for (const s of srcs) {
    let t=""; try { t = await (await fetch(s)).text(); } catch { continue; }
    for (const m of t.matchAll(/path:"([^"]*(project|permit|detail)[^"]*)"/gi)) out.hits.push(m[1]);
    for (const m of t.matchAll(/api\/v3\/cp\/project\/[a-zA-Z-]+/g)) out.hits.push(m[0]);
  }
  out.hits = [...new Set(out.hits)];
  return out;
});
console.log(JSON.stringify(r, null, 1));
process.exit(0);
