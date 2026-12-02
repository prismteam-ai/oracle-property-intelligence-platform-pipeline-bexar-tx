"use strict";

// Replays the Bexar BCAD (HGO) fixture through data_extractor.js and pins the
// County-group records the transform must produce. Run:
//   node --test skills/use-oracle/runtime/counties/bexar/bcad/transforms/data_extractor.test.js

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { test } = require("node:test");

const SCRIPT = path.join(__dirname, "data_extractor.js");
const FIXTURE = path.join(__dirname, "..", "..", "..", "..", "fixtures", "bexar-bcad-replay");

function run(mutate) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "bexar-bcad-"));
  const input = JSON.parse(fs.readFileSync(path.join(FIXTURE, "input.json"), "utf8"));
  if (mutate) mutate(input);
  fs.writeFileSync(path.join(dir, "input.json"), JSON.stringify(input));
  for (const f of ["parcel.json", "address.json"]) fs.copyFileSync(path.join(FIXTURE, f), path.join(dir, f));
  const r = spawnSync(process.execPath, [SCRIPT], { cwd: dir, encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr || r.stdout);
  const read = (n) => JSON.parse(fs.readFileSync(path.join(dir, "data", `${n}.json`), "utf8"));
  const files = fs.readdirSync(path.join(dir, "data"));
  return { dir, read, files };
}

const strip = ({ source_http_request, request_identifier, ...rest }) => rest;

test("seed records pass through unchanged (property CID = published Atlas CID)", () => {
  const { read, dir } = run();
  assert.deepEqual(read("parcel"), JSON.parse(fs.readFileSync(path.join(FIXTURE, "parcel.json"), "utf8")));
  assert.deepEqual(read("address"), JSON.parse(fs.readFileSync(path.join(FIXTURE, "address.json"), "utf8")));
  fs.rmSync(dir, { recursive: true, force: true });
});

test("property, lot and structure from the 2026 detail", () => {
  const { read, dir } = run();
  const p = read("property");
  assert.deepEqual(p.source_http_request, {
    method: "GET",
    url: "https://hgo.harrisgovern.com/bexar/api/property/property-details/property-detail-data",
    multiValueQueryString: { PropertyId: ["348368"], Year: ["2026"] },
  });
  assert.deepEqual(strip(p), {
    parcel_identifier: "348368",
    property_legal_description_text: "CB 5682E CHCB 100 OR BLK 1 LOT 17",
    property_type: "SingleFamily",
    property_usage_type: "Residential",
    build_status: "Improved",
    structure_form: "SingleFamilyDetached",
    property_structure_built_year: 1969,
    subdivision: null,
    zoning: "OCL",
  });
  const s = read("structure");
  assert.equal(s.finished_base_area, 1511);
  assert.equal(s.finished_upper_story_area, 822);
  assert.equal(s.number_of_buildings, 1);
  assert.equal(s.number_of_stories, 1.5);
  assert.equal(read("layout_1").livable_area_sq_ft, 2333);
  fs.rmSync(dir, { recursive: true, force: true });
});

test("yearly tax = sum of per-entity taxable x rate / 100 capped at the freeze ceiling", () => {
  const { read, files, dir } = run();
  assert.deepEqual(files.filter((f) => /^tax_\d{4}\.json$/.test(f)).sort(),
    ["tax_2021.json", "tax_2022.json", "tax_2023.json", "tax_2024.json", "tax_2025.json", "tax_2026.json"]);
  const t = read("tax_2026");
  assert.equal(t.yearly_tax_amount, 4430.19); // freezes on 06, 09, 11, 24, 55 (OV65)
  assert.equal(t.property_market_value_amount, 412710);
  assert.equal(t.property_taxable_value_amount, 280168); // BEXAR COUNTY entity
  assert.equal(t.school_taxable_value_amount, 199380);
  assert.equal(t.period_start_date, "2026-01-01");
  assert.equal(t.source_http_request.multiValueQueryString.Year[0], "2026");
  const line = read("tax_exemption_2026_11");
  assert.deepEqual(strip(line), { tax_year: 2026, tax_rate: 0.285963, taxable_value_amount: 280168, exemption_value: 132542, exemption_type: null });
  fs.rmSync(dir, { recursive: true, force: true });
});

test("sales history from deed history without a price", () => {
  const { read, files, dir } = run();
  assert.equal(files.filter((f) => /^sales_history_\d+\.json$/.test(f)).length, 7);
  const latest = read("sales_history_7");
  assert.deepEqual(strip(latest), { ownership_transfer_date: "2015-01-28" });
  assert.ok(!files.some((f) => f.startsWith("sales_history") && "purchase_price_amount" in read(f.slice(0, -5))));
  assert.deepEqual(strip(read("deed_7")), { deed_type: "Warranty Deed", book: "17066", page: "235", instrument_number: "20150015498" });
  assert.equal(latest.source_http_request.url, "https://hgo.harrisgovern.com/bexar/api/property/property-details/property-deed-history");
  fs.rmSync(dir, { recursive: true, force: true });
});

test("owner names: joint owners, continuation line, FIRST M LAST, companies, confidential", () => {
  const people = (r) => r.files.filter((f) => /^person_\d+\.json$/.test(f)).map((f) => r.read(f.slice(0, -5)))
    .map((p) => [p.first_name, p.middle_name, p.last_name, p.suffix_name].join("|")).sort();
  const withOwner = (owner, grantees) => (input) => {
    for (const k of Object.keys(input)) if (k.startsWith("detail_")) Object.assign(input[k].response.Owner, owner);
    input.deeds.response = grantees.map((g, i) => ({ ...input.deeds.response[0], seq_num: i, grantee: g }));
  };
  let r = run(withOwner({ FullName: "MUNSELL STEVEN W &", AddressLine1: "DAUCGH-MUNSELL PATRICIA" },
    ["ROBERT D ROBINSON JR", "CHAVEZ, ANTONIO A & OLGA S"]));
  assert.deepEqual(people(r), ["Antonio|A|Chavez|", "Olga|S|Chavez|", "Patricia||Daucgh-Munsell|", "Robert|D|Robinson|Jr.", "Steven|W|Munsell|"]);
  assert.ok(!r.read("mailing_address").unnormalized_address.includes("PATRICIA"));
  r = run(withOwner({ FullName: "CITY OF SAN ANTONIO" }, ["BHOOMI INVESTMENTS LLC"]));
  assert.deepEqual(people(r), []);
  assert.ok(r.files.includes("company_1.json") && r.files.includes("company_2.json"));
  // an owner with no mailing address has no County-group edge: not written (validate rejects unused files)
  r = run(withOwner({ FullName: "DOE JANE", AddressLine1: null, AddressLine2: null, AddressLine3: null, AddressCity: null }, []));
  assert.ok(!r.files.includes("mailing_address.json"));
  assert.deepEqual(people(r), []);
  r = run(withOwner({ FullName: "DOE JANE", ConfidentialFlag: "T" }, []));
  assert.ok(!r.files.includes("mailing_address.json"));
  assert.deepEqual(people(r), []);
});
