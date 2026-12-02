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
// Conversion-run copy: the fixture is a read-only copy in bexar-convert/fixtures/.
const FIXTURE = process.env.BEXAR_BCAD_FIXTURE || path.join(__dirname, "..", "..", "fixtures", "bexar-bcad-replay");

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

// Conversion-run change: the 17 name strings (raw BCAD text) whose middle_name failed the lexicon
// pattern ^[A-Z][a-zA-Z\s\-',.]*$ in the full run (2026-11-26). Each must give valid names and
// keep the person.
const RAW_17 = {
  "106337": "MOUNT OLIVE (NON-DEN) TEMPLE",
  "110102": "GILL SAVINGS (S CARL FRIEDSA",
  "110894": "ORTIZ MARY JANE (NEE GUTIERREZ)",
  "113459": "MATTA, MARY / ROGER G (SON)",
  "113635": "BUENO ERIN NICOLE & BUENO EMELIE ALEXANDRA (MINOR)",
  "115228": "GARCIA, EDWARD (EDDIE)",
  "115423": "STORY, R A (RUDY)",
  "117096": "GONZALEZ ADAM J (MINOR)",
  "118941": "PEREZ, ESPERANZA (HOPE) O",
  "119869": "TALLABAS MARY H (DECD)",
  "122896": "LOPEZ, SALVADOR (LOPEZ)",
  "123936": "LOPEZ, SALVADOR (LOPEZ)",
  "124082": "KEO, HAM \u0002 ROM",
  "124120": "GOMEZ FRANCISCA & GOMEZ NATALIE IRENE (MINOR)",
  "125540": "GUTIERREZ JUAN (GUTIERREZ)",
  "132781": "JUAREZ FAITH SERENITY (MINOR)",
  "135265": "PEDIGO, JESSE C (DECD) &",
};
const EXPECTED_17 = require("./name-cleanup-cases.json");

test("name cleanup: parenthetical notes, unclosed '(', control characters (the 17 full-run cases)", () => {
  const MIDDLE_RE = /^[A-Z][a-zA-Z\s\-',.]*$/;
  const NAME_RE = /^[A-Z][a-z]*([ \-',.][A-Za-z][a-z]*)*$/;
  for (const [id, raw] of Object.entries(RAW_17)) {
    const r = run((input) => {
      for (const k of Object.keys(input)) if (k.startsWith("detail_")) Object.assign(input[k].response.Owner, { FullName: raw });
      input.deeds.response = [{ ...input.deeds.response[0], seq_num: 0, grantee: raw }];
    });
    const people = r.files.filter((f) => /^person_\d+\.json$/.test(f)).map((f) => r.read(f.slice(0, -5)));
    const companies = r.files.filter((f) => /^company_\d+\.json$/.test(f)).map((f) => r.read(f.slice(0, -5)).name);
    assert.ok(people.length >= 1, `${id}: person kept`);
    for (const p of people) {
      assert.ok(NAME_RE.test(p.first_name) && NAME_RE.test(p.last_name), `${id}: ${p.first_name} ${p.last_name}`);
      assert.ok(p.middle_name === null || MIDDLE_RE.test(p.middle_name), `${id}: middle ${JSON.stringify(p.middle_name)}`);
    }
    const got = people.map((p) => [p.first_name, p.middle_name, p.last_name, p.suffix_name].join("|")).sort();
    assert.deepEqual({ people: got, companies }, EXPECTED_17[id], id);
    fs.rmSync(r.dir, { recursive: true, force: true });
  }
});

// Conversion-run change: entity words added to COMPANY (2026-11-26). 102933 must be a company,
// not a person "Jv Vista Verde Plaza"; 123409 is a person once its note is removed.
test("company words: JV and other entity abbreviations make a company; names with notes stay people", () => {
  const parties = (raw) => {
    const r = run((input) => {
      for (const k of Object.keys(input)) if (k.startsWith("detail_")) Object.assign(input[k].response.Owner, { FullName: raw });
      input.deeds.response = [{ ...input.deeds.response[0], seq_num: 0, grantee: raw }];
    });
    const out = {
      people: r.files.filter((f) => /^person_\d+\.json$/.test(f)).map((f) => r.read(f.slice(0, -5)))
        .map((p) => [p.first_name, p.middle_name, p.last_name, p.suffix_name].join("|")).sort(),
      companies: r.files.filter((f) => /^company_\d+\.json$/.test(f)).map((f) => r.read(f.slice(0, -5)).name).sort(),
    };
    fs.rmSync(r.dir, { recursive: true, force: true });
    return out;
  };
  assert.deepEqual(parties("VISTA VERDE PLAZA,JV(LARRY G"), { people: [], companies: ["VISTA VERDE PLAZA,JV(LARRY G"] });
  assert.deepEqual(parties("CANAS, (HERNANDEZ) YOLANDA"), { people: ["Yolanda||Canas|"], companies: [] });
  for (const raw of ["K & N JV", "ESTES & GANDHI PC", "TIOA MASTERS LIMITED PTSHP", "COUNTRY OAKS MHC LLLP",
    "HOLD OR FLIP LLLC", "HOME SAVINGS OF AMERICA FSB", "WOODLAWN TRST", "HEINZ JANICE M TRSTE", "WILDWOOD MGMT",
    "ASSOCIATES FINANCIAL SVCS", "GUADALUPE CULTURAL ARTS CTR", "SAN ANTONIO INTL HOTELS", "CAMINO DEL REY BAPTIST CHRCH"]) {
    const p = parties(raw);
    assert.deepEqual(p, { people: [], companies: [raw] }, raw);
  }
  // Not company words: initials "LC", given name "PA", surname "NA" stay people.
  assert.deepEqual(parties("GRAHAM LC MAURICE III").companies, []);
  assert.deepEqual(parties("FRAUSTO, JUAN JR & PA").companies, []);
});
