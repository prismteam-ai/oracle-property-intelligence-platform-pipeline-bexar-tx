"use strict";

// Replays the Bexar Tax Office (ACT) fixture through data_extractor.js and pins the
// County-group Tax records the transform must produce. Run:
//   node --test skills/use-oracle/runtime/counties/bexar/tax-office/transforms/data_extractor.test.js

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { test } = require("node:test");

const SCRIPT = path.join(__dirname, "data_extractor.js");
const FIXTURE = path.join(__dirname, "..", "..", "..", "..", "fixtures", "bexar-tax-office-replay");
const expected = JSON.parse(fs.readFileSync(path.join(FIXTURE, "expected-row.json"), "utf8"));

function run(mutate) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "bexar-tax-office-"));
  const input = JSON.parse(fs.readFileSync(path.join(FIXTURE, "input.json"), "utf8"));
  if (mutate) mutate(input);
  fs.writeFileSync(path.join(dir, "input.json"), JSON.stringify(input));
  for (const f of ["parcel.json", "address.json"]) fs.copyFileSync(path.join(FIXTURE, f), path.join(dir, f));
  const r = spawnSync(process.execPath, [SCRIPT], { cwd: dir, encoding: "utf8" });
  const out = path.join(dir, "data");
  const read = (n) => JSON.parse(fs.readFileSync(path.join(out, `${n}.json`), "utf8"));
  const files = fs.existsSync(out) ? fs.readdirSync(out) : [];
  return { r, dir, read, files, input };
}
const done = (dir) => fs.rmSync(dir, { recursive: true, force: true });

test("seed and published property records pass through unchanged", () => {
  const { r, read, dir, input } = run();
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(read("parcel"), JSON.parse(fs.readFileSync(path.join(FIXTURE, "parcel.json"), "utf8")));
  assert.deepEqual(read("address"), JSON.parse(fs.readFileSync(path.join(FIXTURE, "address.json"), "utf8")));
  assert.deepEqual(read("property"), input.published_property);
  done(dir);
});

test("tax rows equal the pinned expectation, years 2003-2020 only", () => {
  const { r, read, files, dir } = run();
  assert.equal(r.status, 0, r.stderr);
  const taxes = files.filter((f) => /^tax_\d{4}\.json$/.test(f)).map((f) => f.slice(0, -5)).sort();
  assert.deepEqual(taxes, Object.keys(expected.tax).sort());
  for (const t of taxes) assert.deepEqual(read(t), expected.tax[t]);
  assert.ok(taxes.every((t) => Number(t.slice(4)) >= 2003 && Number(t.slice(4)) <= 2020));
  done(dir);
});

test("provenance is the levy request; request_identifier is the BCAD Property ID", () => {
  const { read, dir, input } = run();
  const t = read("tax_2005");
  assert.deepEqual(t.source_http_request, input.levy.source_http_request);
  assert.equal(t.source_http_request.multiValueQueryString.can[0], expected.can);
  assert.equal(t.request_identifier, expected.request_identifier);
  done(dir);
});

test("fee rule: 2003-2007 written; 2008+ withheld for an account with a fee line", () => {
  const { read, dir } = run();
  assert.equal(read("tax_2005").yearly_tax_amount, 2749.27);
  assert.equal(read("tax_2007").yearly_tax_amount !== null, true);
  assert.equal(read("tax_2015").yearly_tax_amount, null);
  assert.equal(read("tax_2015").property_market_value_amount, 317500);
  done(dir);
});

test("fee rule: 2008+ written once the breakdown shows a city and no fee line", () => {
  const { read, dir } = run((input) => {
    input.levy.response = input.levy.response
      .replace(/FED STMWTR FEE/g, "CITY - SAN ANTONIO");
  });
  assert.notEqual(read("tax_2015").yearly_tax_amount, null);
  done(dir);
});

test("fee rule: 2008+ withheld when no city is printed even without a fee line", () => {
  const { read, dir } = run((input) => {
    input.levy.response = input.levy.response.replace(/FED STMWTR FEE/g, "EMER.SERV.DIST. #2");
  });
  assert.equal(read("tax_2015").yearly_tax_amount, null);
  done(dir);
});

test("a levy page for another account fails the parcel", () => {
  const { r, dir } = run((input) => { input.levy.source_http_request.multiValueQueryString.can = ["000000000000"]; });
  assert.notEqual(r.status, 0);
  done(dir);
});
