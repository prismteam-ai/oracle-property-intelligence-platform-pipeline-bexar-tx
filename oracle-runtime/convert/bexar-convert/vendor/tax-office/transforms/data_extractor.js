// Bexar County, TX — Tax Assessor-Collector (ACT webdev) County data-group transform.
// Fills Tax for tax years 2003-2020 only; BCAD (HGO) writes 2021-2026.
//
// Input (Elephant CLI 2 scripts mode, multi-request prepare output, container-trimmed):
//   input.json   {levy: {source_http_request, response}, detail: {...}}
//                levy   = reports/jurisdictiondetail.jsp?can={CAN}&ownerno=0
//                detail = showdetail2.jsp?can={CAN}  (current year only; nothing mapped)
//   parcel.json, address.json   published Atlas Seed records, copied unchanged
//   input.json.published_property  published Atlas County property record, copied unchanged
// Output: data/property.json, data/tax_<year>.json; the CLI's scripts-mode root builder
// writes property_has_tax and the Seed group.
//
// Storm-water fee: the year row's "Tax Levy" includes the Federal Stormwater Fee
// (non-ad-valorem; approved by Commissioners Court in 2008; only improved land in
// unincorporated Bexar; never on property exempt from ad valorem tax). Only open-balance
// years print the per-jurisdiction split, so for 2003-2020 the fee is excluded by rule:
//   2003-2007                      levy written (fee did not exist)
//   2008-2020, levy 0              written (no tax and no fee)
//   2008-2020, account printed in a city on its breakdown and never with a fee line
//                                  written (fee applies only outside cities)
//   otherwise                      yearly_tax_amount null (fee may be inside the levy)
"use strict";
const fs = require("fs");
const path = require("path");

const FIRST_YEAR = 2003;
const LAST_YEAR = 2020; // 2021+ is the BCAD track's
const FEE_FIRST_YEAR = 2008;
const OUT = "data";
// Incorporated places in Bexar County as the Tax Office may print them.
const CITIES = ["SAN ANTONIO", "ALAMO HEIGHTS", "BALCONES HEIGHTS", "CASTLE HILLS", "CHINA GROVE", "CONVERSE",
  "ELMENDORF", "FAIR OAKS RANCH", "GREY FOREST", "HELOTES", "HILL COUNTRY VILLAGE", "HOLLYWOOD PARK", "KIRBY",
  "LEON VALLEY", "LIVE OAK", "LYTLE", "OLMOS PARK", "SANDY OAKS", "SCHERTZ", "SELMA", "SHAVANO PARK", "SOMERSET",
  "ST. HEDWIG", "ST HEDWIG", "TERRELL HILLS", "UNIVERSAL CITY", "VON ORMY", "WINDCREST", "CIBOLO", "GARDEN RIDGE"];

const warnings = [];
const warn = (m) => warnings.push(m);

// ---------- one parse of the levy page ----------
const ENT = { "&nbsp;": " ", "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'" };
const txt = (h) => h.replace(/<!--[\s\S]*?-->/g, " ").replace(/<[^>]+>/g, " ")
  .replace(/&(nbsp|amp|lt|gt|quot|#39);/g, (m) => ENT[m]).replace(/\s+/g, " ").trim();
function parseLevy(html) {
  const tables = html.match(/<table[\s\S]*?<\/table>/g) || [];
  const rows = (t) => (t.match(/<tr>[\s\S]*?<\/tr>/g) || []).map((tr) => {
    const o = {};
    for (const m of tr.matchAll(/<td[^>]*data-label="([^"]+)"[^>]*>([\s\S]*?)<\/td>/g)) o[m[1]] = txt(m[2]);
    return o;
  }).filter((o) => Object.keys(o).length);
  const acct = /Account No\.:\s*<\/b>\s*(?:&nbsp;)?\s*(\d{12})/.exec(html);
  return { can: acct && acct[1], years: tables.length ? rows(tables[0]) : [], juris: tables.slice(1).flatMap(rows) };
}
const money = (s) => {
  const m = /^(\()?\$?([\d,]+(?:\.\d+)?)\)?$/.exec((s || "").trim());
  if (!m) return null;
  const v = Number(m[2].replace(/,/g, ""));
  return m[1] ? -v : v;
};

// ---------- output ----------
fs.mkdirSync(OUT, { recursive: true });
const write = (name, obj) => fs.writeFileSync(path.join(OUT, `${name}.json`), JSON.stringify(obj, null, 2));

// ---------- input ----------
const input = JSON.parse(fs.readFileSync("input.json", "utf8"));
const parcel = JSON.parse(fs.readFileSync("parcel.json", "utf8"));
const property = input.published_property;
if (!property) throw new Error("input.json carries no published_property");
if (String(property.parcel_identifier) !== String(parcel.parcel_identifier))
  throw new Error(`property ${property.parcel_identifier} != parcel ${parcel.parcel_identifier}`);
const levy = input.levy;
if (!levy || typeof levy.response !== "string") throw new Error("no levy capture");
const page = parseLevy(levy.response);
const can = (levy.source_http_request.multiValueQueryString.can || [])[0];
if (!page.can || page.can !== can) throw new Error(`levy page account ${page.can} != requested ${can}`);

// Published records unchanged: seed fixes the property CID, property is the published record.
write("parcel", parcel);
write("address", JSON.parse(fs.readFileSync("address.json", "utf8")));
write("property", property);

// ---------- fee evidence from the printed breakdown (any year) ----------
const names = page.juris.map((j) => (j["Jurisdiction Name"] || "").toUpperCase());
const feeLine = names.some((n) => /STMWTR|STORM ?WATER/.test(n));
const inCity = names.some((n) => !/\bISD\b|\bSID\b|DIST|COLLEGE|AUTHORITY|FLOOD|COUNTY/.test(n) &&
  CITIES.some((c) => n === c || n === `CITY - ${c}` || n === `CITY OF ${c}`));
const unknownJuris = [...new Set(names)].filter((n) => !/STMWTR|\bISD\b|\bSID\b|DIST|COLLEGE|AUTHORITY|FLOOD|COUNTY/.test(n) &&
  !CITIES.some((c) => n === c || n === `CITY - ${c}` || n === `CITY OF ${c}`));
if (unknownJuris.length) warn(`jurisdiction names not classified: ${unknownJuris.join(", ")}`);

// ---------- tax per year 2003-2020 ----------
const seen = new Set();
const feeWithheld = [];
for (const r of page.years) {
  const y = Number(r.Year);
  if (!(y >= FIRST_YEAR && y <= LAST_YEAR)) continue;
  if (seen.has(y)) { warn(`duplicate year row ${y}; first kept`); continue; }
  seen.add(y);
  const levyAmt = money(r["Tax Levy"]);
  const market = money(r["Market Value"]);
  let yearly = levyAmt;
  if (y >= FEE_FIRST_YEAR && levyAmt !== 0 && !(inCity && !feeLine)) { yearly = null; feeWithheld.push(y); }
  const tax = {
    source_http_request: levy.source_http_request,
    request_identifier: String(parcel.request_identifier), // BCAD Property ID; the CAN is in source_http_request
    tax_year: y,
    period_start_date: `${y}-01-01`,
    period_end_date: `${y}-12-31`,
    property_building_amount: null,
    monthly_tax_amount: null,
    yearly_tax_amount: yearly,
  };
  if (market !== null) tax.property_market_value_amount = market;
  write(`tax_${y}`, tax);
}
if (feeWithheld.length)
  warn(`yearly tax withheld (storm-water fee cannot be separated): ${feeWithheld.length} years${feeLine ? " (fee line printed)" : inCity ? "" : " (no city on printed breakdown)"}`);
if (warnings.length) console.error(`[bexar-tax-office ${can}] ${warnings.join(" | ")}`);
