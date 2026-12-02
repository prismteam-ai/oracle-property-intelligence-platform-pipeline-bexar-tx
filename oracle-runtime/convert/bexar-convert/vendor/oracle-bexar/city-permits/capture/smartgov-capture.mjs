// SmartGov (Converse, Universal City) permit detail capture with the approved browser
// profile (use-oracle/reference/source-access.md §3). One worker; the measured safe
// rate is 4 workers (bexar-sources.yaml), so one worker stays well under it.
//
//   PLAYWRIGHT_DIR=<dir holding node_modules/playwright> HS=<chrome-headless-shell> \
//   node smartgov-capture.mjs <seed.csv> <out-dir> [record-guid ...]
//
// seed.csv: request_identifier,jurisdiction,record_guid,detail_url (pilot seed format).
// Writes <out-dir>/<guid>/detail.html.gz (full page) and receipt.json (exact request,
// status, bytes, sha256 of the page text). Readiness: the page text holds
// "Record Number" and "Location" and is larger than 20 kB.
import { createRequire } from "node:module";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";

const require = createRequire(path.join(process.env.PLAYWRIGHT_DIR ?? process.cwd(), "node_modules") + "/");
const { chromium } = require("playwright");
const UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36";
const BASES = {
  converse: "https://ci-converse-tx.smartgovcommunity.com",
  "universal-city": "https://ci-universalcity-tx.smartgovcommunity.com",
};

const [, , seedCsv, outDir, ...pick] = process.argv;
const rows = fs.readFileSync(seedCsv, "utf8").trim().split(/\r?\n/).slice(1).map((l) => l.split(","));
const want = pick.length ? rows.filter((r) => pick.includes(r[0])) : rows;

const browser = await chromium.launch({
  executablePath: process.env.HS,
  headless: true,
  args: ["--no-sandbox", "--disable-web-security", "--disable-features=site-per-process", "--hide-scrollbars"],
});
const ctx = await browser.newContext({ userAgent: UA, extraHTTPHeaders: { "Accept-Language": "en-US,en;q=0.9" } });
await ctx.addInitScript(() => Object.defineProperty(navigator, "webdriver", { get: () => undefined }));
await ctx.route("**/*", (r) =>
  ["image", "stylesheet", "font", "media", "websocket"].includes(r.request().resourceType()) ? r.abort() : r.continue());
const page = await ctx.newPage();
const warmed = new Set();
for (const [id, jurisdiction] of want) {
  const base = BASES[jurisdiction];
  if (!base) throw new Error(`unknown SmartGov jurisdiction ${jurisdiction}`);
  if (!warmed.has(jurisdiction)) {
    await page.goto(`${base}/Public/Home`, { waitUntil: "domcontentloaded" });
    warmed.add(jurisdiction);
  }
  const url = `${base}/PermittingPublic/PermitLandingPagePublic/Index/${id}`;
  let ready = false, status = null, html = "";
  for (let attempt = 0; attempt < 3 && !ready; attempt++) {
    try {
      status = (await page.goto(`${url}?_conv=1`, { waitUntil: "domcontentloaded", timeout: 30000 }))?.status() ?? null;
      await page.waitForFunction(() => /Record Number/.test(document.body?.innerText || "") && /Location/.test(document.body.innerText), null, { timeout: 15000 });
      html = await page.content();
      ready = html.length > 20000;
    } catch (e) {
      console.error(`retry ${id}: ${e.message.split("\n")[0]}`);
    }
  }
  const dir = path.join(outDir, id);
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, "detail.html.gz"), zlib.gzipSync(html));
  const receipt = {
    request_identifier: id,
    jurisdiction,
    source_http_request: { method: "GET", url, multiValueQueryString: { _conv: ["1"] } },
    http_status: status,
    ready,
    bytes: Buffer.byteLength(html),
    sha256: crypto.createHash("sha256").update(html).digest("hex"),
    captured_at: new Date().toISOString(),
    browser_profile: "use-oracle/reference/source-access.md §3",
  };
  fs.writeFileSync(path.join(dir, "receipt.json"), JSON.stringify(receipt, null, 1));
  console.log(id, jurisdiction, status, ready, receipt.bytes);
}
await browser.close();
