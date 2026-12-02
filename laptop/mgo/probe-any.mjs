// One-window probe for any MGO jurisdiction by name; learns its JID from the page's own request.
import { attach, pickMgoTab } from "./lib.mjs";
import { CITIES, Pacer, searchWindow, log } from "./mgo.mjs";
const [city, start, end] = process.argv.slice(2);
const { context } = await attach();
const page = await pickMgoTab(context);
const pacer = new Pacer({ floorMs: 20_000, jitterMs: 5_000 });
let r = await searchWindow(page, pacer, city, start, end, { maxPages: 1 });
if (r.outcome === "redo" && /JURISDICTIONID/.test(r.reason)) {
  const jid = JSON.parse(r.reason.slice(r.reason.indexOf("{"))).filters.JURISDICTIONID;
  CITIES[city] = jid; log(city, "jid", jid);
  r = await searchWindow(page, pacer, city, start, end, { maxPages: 1 });
}
const counts = {}; for (const p of r.pages) for (const x of p.body.data) counts[x.projectStatus] = (counts[x.projectStatus] ?? 0) + 1;
const cur = await page.evaluate(() => (document.body.innerText.match(/Current Jurisdiction:\s*\n?\s*([^\n]+)/) || [])[1]);
log(JSON.stringify({ city, jid: CITIES[city], start, end, outcome: r.outcome, reason: r.reason, totalRows: r.totalRows, counts, statuses: r.statuses, current: cur }));
process.exit(0);
