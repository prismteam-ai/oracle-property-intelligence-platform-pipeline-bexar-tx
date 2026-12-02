// node --test skills/use-oracle/runtime/counties/bexar/city-permits/transform/handler.test.mjs
// Synthetic records shaped like extract/extract_records.py output (no captured data).
import test from "node:test";
import assert from "node:assert/strict";

import {
  handler,
  instantToCentralDate,
  mapPermit,
  mdyToIso,
  money,
} from "./handler.js";

const GET = { method: "GET", url: "https://example.smartgovcommunity.com/PermittingPublic/PermitLandingPagePublic/Index/x", multiValueQueryString: { _conv: ["1"] } };

const smartgov = {
  source: "smartgov", jurisdiction: "converse", source_record_id: "guid-1", source_http_request: GET,
  fields: { "Record Number": "2026-0001", "Record Type": "Re-Roof", Status: "Closed", Created: "1/2/2026",
    Submitted: "1/3/2026", Issued: "1/5/2026", Closed: "2/1/2026", "Current Fees": "$0.00" },
  withheld: [],
};
const leonValley = (type, status = "Permit Issued") => ({
  source: "leon-valley-pdf", jurisdiction: "leon-valley", source_record_id: "2026-9", source_http_request: { method: "GET", url: "https://www.leonvalleytexas.gov/x.pdf" },
  fields: { Project: "2026-9", "Project Type": type, Status: status, Created: "7/1/2026", "Total Fees": "$1,102.50", "Business Name": "Example LLC" },
  withheld: ["Applicant Email", "Applicant Phone"],
});
const cloudpermit = {
  source: "cloudpermit", jurisdiction: "balcones-heights", source_record_id: "US-TX05384-B-2026-1",
  source_http_request: { method: "POST", url: "https://us.cloudpermit.com/api/command/public-records/search-applications", headers: { "content-type": "application/json" }, json: { skip: 0 } },
  fields: { "Record No": "BLDG-2027-1", Category: "Signs", "Work Type": "New", "Work Target": "Wall Sign", State: "execution.state/permit-issued", Submitted: "2026-11-20T03:30:00Z" },
  withheld: [],
};
const swq = {
  source: "bexar-swq", jurisdiction: "unincorporated-bexar", source_record_id: "7", source_http_request: { method: "GET", url: "https://maps.bexar.org/arcgis/rest/services/PW/SWQ_Permits/MapServer/0/query" },
  fields: { PERMIT_NUMBER: "1757", ISSUED_DATE: 1597276800000, PERMIT_STATUS: "Canceled" },
  withheld: ["PROPERTY_OWNER_ADDRESS"],
};

test("dates and money", () => {
  assert.equal(mdyToIso("7/1/2026"), "2026-07-01");
  assert.equal(mdyToIso("- -"), null);
  assert.equal(money("$1,102.50"), 1102.5);
  assert.equal(money(undefined), null);
  // 03:30Z on Nov 20 is still Nov 19 in Texas (CST, UTC-6)
  assert.equal(instantToCentralDate("2026-11-20T03:30:00Z"), "2026-11-19");
  // 04:30Z on Jul 2 is Jul 1 23:30 CDT (UTC-5)
  assert.equal(instantToCentralDate("2026-07-02T04:30:00Z"), "2026-07-01");
});

test("SmartGov re-roof: type, action, lifecycle dates, closed after issue = completed, no fee from balance", () => {
  const out = mapPermit(smartgov);
  assert.equal(out.improvement_type, "Roofing");
  assert.equal(out.improvement_action, "Replacement");
  assert.equal(out.improvement_status, "Completed");
  assert.equal(out.application_received_date, "2026-01-03");
  assert.equal(out.permit_issue_date, "2026-01-05");
  assert.equal(out.permit_close_date, "2026-02-01");
  assert.equal(out.fee, undefined);
  assert.equal(out.permit_required, true);
  assert.equal(out.contractor_type, null);
});

test("Leon Valley: suffix stripped, construction split by class, fee kept, contractor and contact data not written", () => {
  const a = mapPermit(leonValley("Building - New Construction (Commercial)"));
  assert.equal(a.improvement_type, "CommercialConstruction");
  assert.equal(a.improvement_action, "New");
  assert.equal(a.fee, 1102.5);
  assert.equal(a.improvement_status, "Permitted");
  assert.ok(!JSON.stringify(a).includes("Example LLC"));
  assert.equal(mapPermit(leonValley("Plumbing- Irrigation (R)")).improvement_type, "LandscapeIrrigation");
  assert.equal(mapPermit(leonValley("Access/Drivewa y Permit (Residential)")).improvement_type, "DrivewayPermit");
  assert.equal(mapPermit(leonValley("Food Permit (Commercial)")), null);
  assert.equal(mapPermit(leonValley("Garage Sales")), null);
});

test("unmapped codes warn and keep the record", () => {
  const warnings = [];
  const out = mapPermit(leonValley("Brand New Thing (Residential)", "Odd Status"), (w) => warnings.push(w));
  assert.equal(out.improvement_type, null);
  assert.equal(out.improvement_status, null);
  assert.equal(warnings.length, 2);
});

test("Cloudpermit sign: no lexicon type, action from work type, Texas-day submission", () => {
  const out = mapPermit(cloudpermit);
  assert.equal(out.improvement_type, null);
  assert.equal(out.improvement_action, "New");
  assert.equal(out.application_received_date, "2026-11-19");
  assert.deepEqual(out.source_http_request.headers, { "content-type": "application/json" });
});

test("SWQ: site development, UTC day, cancelled", () => {
  const out = mapPermit(swq);
  assert.equal(out.improvement_type, "SiteDevelopment");
  assert.equal(out.permit_issue_date, "2020-08-13");
  assert.equal(out.improvement_status, "Cancelled");
});

test("handler writes property, one improvement per permit, relationships; dedupes repeats; skips out-of-scope", async () => {
  const written = {};
  const rels = [];
  const permits = [smartgov, smartgov, leonValley("Food Permit (Commercial)"), swq];
  await handler({
    readCapture: async (name) => JSON.stringify(name === "permits" ? permits : { parcel_identifier: "1", property_type: "SingleFamily" }),
    writeJson: async (name, value) => { written[name] = value; },
    writeRelationship: async (r) => rels.push(r),
  });
  assert.deepEqual(Object.keys(written).sort(), ["property", "property_improvement_1", "property_improvement_2"]);
  assert.equal(rels.length, 2);
  assert.ok(rels.every((r) => r.type === "property_has_property_improvement" && r.from === "property"));
});

test("handler writes nothing when every permit is out of scope", async () => {
  const written = {};
  await handler({
    readCapture: async (name) => JSON.stringify(name === "permits" ? [leonValley("Animal Tag")] : {}),
    writeJson: async (name, value) => { written[name] = value; },
    writeRelationship: async () => {},
  });
  assert.deepEqual(written, {});
});
