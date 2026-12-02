// One-window probe: is the Helotes (JID 159) contractor-license gate gone for the logged-in account?
import { writeFileSync } from "node:fs";
import { attach, pickMgoTab } from "./lib.mjs";
import { Pacer, searchWindow, log } from "./mgo.mjs";

const [start, end] = [process.argv[2] ?? "2026-10-27", process.argv[3] ?? "2026-11-30"];
const { context } = await attach();
const page = await pickMgoTab(context);
const pacer = new Pacer({ floorMs: 20_000, jitterMs: 5_000 });
const r = await searchWindow(page, pacer, "Helotes", start, end, { maxPages: 1 });
const header = await page.evaluate(() => (document.querySelector("header, .p-toolbar, nav")?.innerText ?? "").slice(0, 400)).catch(() => "");
const gateText = await page.evaluate(() => /Please associate a contractor license/i.test(document.body.innerText));
const counts = {};
for (const p of r.pages) for (const row of p.body.data) counts[row.ProjectStatus ?? row.STATUS ?? row.Status ?? JSON.stringify(Object.keys(row)).slice(0, 80)] = (counts[row.ProjectStatus ?? row.STATUS ?? row.Status ?? JSON.stringify(Object.keys(row)).slice(0, 80)] ?? 0) + 1;
const out = { start, end, outcome: r.outcome, reason: r.reason, totalRows: r.totalRows, statusOptions: r.statuses, page1StatusCounts: counts, gateTextVisible: gateText, header,
  sampleKeys: r.pages[0]?.body?.data?.[0] ? Object.keys(r.pages[0].body.data[0]) : null };
writeFileSync("/Users/utkuozdil/bexar-data/mgo/probe-helotes.json", JSON.stringify(out, null, 1));
if (r.pages[0]) writeFileSync("/Users/utkuozdil/bexar-data/mgo/probe-helotes-page1.json", r.pages[0].text);
log(JSON.stringify(out));
process.exit(0);
