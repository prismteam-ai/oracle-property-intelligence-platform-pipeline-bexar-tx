import { chromium } from "playwright-core";
const b = await chromium.connectOverCDP("http://127.0.0.1:9333");
const page = b.contexts()[0].pages().find(p => p.url().includes("kirby.portal.iworq.net"));
for (const f of page.frames()) {
  try {
    const n = await f.locator("select").count();
    if (!n) continue;
    console.log("frame", f.url());
    const opts = await f.locator("select option").evaluateAll(os => os.map(o => o.value + "=" + o.textContent.trim()));
    console.log("options", opts.join(" | "));
    const form = await f.locator("form").evaluateAll(fs => fs.map(x => x.method + " " + x.action + " " + [...x.elements].map(e=>e.name).join(",")));
    console.log("forms", form.join("\n"));
  } catch (e) { console.log("err", e.message); }
}
process.exit(0);
