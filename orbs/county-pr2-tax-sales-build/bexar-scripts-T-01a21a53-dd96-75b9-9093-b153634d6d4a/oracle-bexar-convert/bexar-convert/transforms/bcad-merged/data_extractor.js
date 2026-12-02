// Bexar County, TX — BCAD (Harris Govern HGO public portal) County data-group transform.
//
// Input (Elephant CLI scripts mode, multi-request prepare output):
//   input.json    {detail_<year>: {source_http_request, response}, rate_<year>: {...}, deeds: {...}}
//                 detail = /property-details/property-detail-data?PropertyId=&Year=
//                 rate   = /property-details/property-taxing-jurisdiction-and-rate?PropertyId=&Year=
//                 deeds  = /property-details/property-deed-history?propertyId=
//   parcel.json, address.json   the published Seed records, copied unchanged (property CID)
// Output: data/*.json — County-group entities and relationship_<key>_<n>.json files.
//
// Every entity carries the exact request of the response it came from. No lexicon class
// accepts source_payload, so unmapped source fields are listed in the findings doc only.
"use strict";
const fs = require("fs");
const path = require("path");

const TAX_YEARS = [2021, 2022, 2023, 2024, 2025, 2026];
const OUT = "data";

// ---------- small helpers ----------
const clean = (s) => (s == null ? null : String(s).replace(/\s+/g, " ").trim() || null);
const num = (v) => (v == null || v === "" || isNaN(Number(v)) ? null : Number(v));
const round2 = (x) => Math.round(x * 100 + 1e-7) / 100;
const warnings = [];
const warn = (m) => warnings.push(m);

function isoDate(mdY) {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(clean(mdY) || "");
  return m ? `${m[3]}-${m[1]}-${m[2]}` : null;
}

function titleWord(w) {
  return w
    .toLowerCase()
    .replace(/(^|[-'])([a-z])/g, (_, p, c) => p + c.toUpperCase());
}

// ---------- output ----------
fs.mkdirSync(OUT, { recursive: true });
const relCount = {};
function write(name, obj) {
  fs.writeFileSync(path.join(OUT, `${name}.json`), JSON.stringify(obj, null, 2));
}
function rel(key, from, to) {
  relCount[key] = (relCount[key] || 0) + 1;
  write(`relationship_${key}_${relCount[key]}`, { from: { "/": `./${from}.json` }, to: { "/": `./${to}.json` } });
}

// ---------- input ----------
const input = JSON.parse(fs.readFileSync("input.json", "utf8"));
const parcel = JSON.parse(fs.readFileSync("parcel.json", "utf8"));
const seedAddress = JSON.parse(fs.readFileSync("address.json", "utf8"));
const rid = String(parcel.request_identifier);

const detailYears = Object.keys(input)
  .filter((k) => /^detail_\d{4}$/.test(k))
  .map((k) => Number(k.slice(7)))
  .sort();
if (!detailYears.length) throw new Error(`no detail capture for ${rid}`);
// Property facts come from the certified 2026 roll, or 2027 for accounts created after it.
const currentYear = detailYears.includes(2026) ? 2026 : Math.max(...detailYears);
const cur = input[`detail_${currentYear}`];
const D = cur.response;
if (String(D.PropertyId) !== rid) throw new Error(`detail PropertyId ${D.PropertyId} != ${rid}`);
const base = (req) => ({ source_http_request: req, request_identifier: rid });

// Seed records unchanged: they fix the property CID to the published one.
write("parcel", parcel);
write("address", seedAddress);

// ---------- classification ----------
const improvements = D.Improvements || [];
const land = D.Land || [];
const mainImp = improvements.find((i) => (i.Details || []).some((d) => d.IsMainArea)) || improvements[0] || null;
const stateCode = clean(
  (mainImp && mainImp.ImprvStateCode && mainImp.ImprvStateCode.Code) ||
    (land[0] && land[0].StateCode) ||
    (D.Values && D.Values.StateCode)
);
const useCode = clean(D.Values && D.Values.PropertyUseCode && D.Values.PropertyUseCode.Code);
const improved = improvements.length > 0;

function propertyType(sc) {
  const t = {
    A1: "SingleFamily",
    A2: "MobileHome",
    B1: "MultipleFamily",
    B2: "MultipleFamily",
    C1: "VacantLand",
    O1: "VacantLand",
    D1: "LandParcel",
    D2: "LandParcel",
  }[sc];
  if (t) return t === "VacantLand" && improved ? "Building" : t;
  if (/^E/.test(sc || "")) return mainImp && /^LA/.test(mainCode(mainImp)) ? "SingleFamily" : "LandParcel";
  if (/^[FJ]/.test(sc || "")) return improved ? "Building" : "LandParcel";
  warn(`unmapped state code ${sc} for property_type`);
  return improved ? "Building" : "VacantLand";
}
function mainCode(imp) {
  const d = (imp.Details || []).find((x) => x.IsMainArea);
  return (d && d.ImprvDetTypeCode && d.ImprvDetTypeCode.Code) || "";
}
function usageType(sc) {
  const byUse = { "5600": "Church", "350": "AutoSalesRepair" }[useCode];
  if (byUse) return byUse;
  if (/^[ABEO]/.test(sc || "")) return "Residential";
  if (/^D/.test(sc || "")) return "Agricultural";
  if (sc === "C1") return /^COM/.test(D.Values.RollCode || "") ? "Commercial" : "Residential";
  if (sc === "F1") return "Commercial";
  if (sc === "F2") return "Industrial";
  if (/^J/.test(sc || "")) return "Utility";
  warn(`unmapped state code ${sc} / use ${useCode} for property_usage_type`);
  return "Unknown";
}
const structureForm = { A1: "SingleFamilyDetached", A2: "ManufacturedHomeOnLand" }[stateCode] || null;

function subdivision() {
  const d = clean(D.Values.AbsSubdvCode && D.Values.AbsSubdvCode.Description);
  const m = d && /\(([^)]+)\)/.exec(d);
  return m ? m[1].trim() : null;
}

function builtYear() {
  if (!mainImp) return null;
  const ys = (mainImp.Details || []).filter((d) => d.IsMainArea && d.YearBuilt > 0).map((d) => d.YearBuilt);
  return ys.length ? Math.min(...ys) : null;
}

// ---------- property ----------
const legal = clean([D.Values.LegalDescription, D.Values.LegalDescription2].filter(Boolean).join(" "));
write("property", {
  ...base(cur.source_http_request),
  parcel_identifier: rid,
  property_legal_description_text: legal,
  property_type: propertyType(stateCode),
  property_usage_type: usageType(stateCode),
  build_status: improved ? "Improved" : "VacantLand",
  structure_form: structureForm,
  property_structure_built_year: builtYear(),
  subdivision: subdivision(),
  zoning: clean(D.ZoningCode),
  // BCAD subset "HIST|Historic" marks properties in a designated historic district
  ...(/^HIST\|/.test(D.Values.SubsetCode || "") ? { historic_designation: true } : {}),
});
// property_has_address/lot/layout/sales_history/tax are written by the CLI's scripts-mode
// root builder (relationship_property_<entity>.json); property_has_parcel and
// person|company_has_property are not in its key list, so they are not emitted (findings: gaps).

// ---------- lot ----------
if (land.length) {
  const sqft = land.reduce((s, l) => s + (num(l.SizeSquareFeet) || 0), 0);
  const acres = land.reduce((s, l) => s + (num(l.SizeAcres) || 0), 0);
  write("lot", {
    ...base(cur.source_http_request),
    lot_type: acres > 0 ? (acres > 0.25 ? "GreaterThanOneQuarterAcre" : "LessThanOrEqualToOneQuarterAcre") : null,
    // BCAD effective frontage/depth; only for a single land segment, where it describes the lot
    lot_length_feet: land.length === 1 && num(land[0].EffectiveDepth) > 0 ? Math.round(num(land[0].EffectiveDepth)) : null,
    lot_width_feet: land.length === 1 && num(land[0].EffectiveFront) > 0 ? Math.round(num(land[0].EffectiveFront)) : null,
    lot_area_sqft: sqft > 0 ? Math.round(sqft) : null,
    lot_size_acre: acres > 0 ? Math.round(acres * 10000) / 10000 : null,
    landscaping_features: null,
    view: null,
    fencing_type: null,
    fence_height: null,
    fence_length: null,
    driveway_material: null,
    driveway_condition: null,
    lot_condition_issues: null,
    ...paving(),
  });
}
function paving() {
  const p = { ASP: "Asphalt", CON: "Concrete" };
  const rows = [];
  improvements.forEach((i) => (i.Details || []).forEach((d) => p[d.ImprvDetTypeCode.Code] && rows.push(d)));
  if (!rows.length) return {};
  const types = [...new Set(rows.map((d) => p[d.ImprvDetTypeCode.Code]))];
  const out = { paving_area_sqft: rows.reduce((s, d) => s + (num(d.ImprvDetArea) || 0), 0) };
  if (types.length === 1) out.paving_type = types[0];
  return out;
}

// ---------- structure + layouts ----------
const LIVING = { LA: "1st Floor", LA2: "2nd Floor", LA3: "3rd Floor" };
const SPACE = {
  LA: ["Living Area", true, false],
  LA2: ["Living Area", true, false],
  LA3: ["Living Area", true, false],
  AG: ["Attached Garage", false, false],
  GAR: ["Detached Garage", false, false],
  CP: ["Attached Carport", false, true],
  CPT: ["Detached Carport", false, true],
  OP: ["Open Porch", false, true],
  OPP: ["Open Porch", false, true],
  PA: ["Patio", false, true],
  PAC: ["Terrace", false, true],
  DCK: ["Deck", false, true],
  RSW: ["Outdoor Pool", false, true],
  SPA: ["Hot Tub / Spa Area", false, true],
  RSH: ["Shed", false, true],
  RMS: ["Shed", false, true],
  SH1: ["Shed", false, true],
};
const LAYOUT_NULLS = [
  "flooring_material_type", "has_windows", "window_design_type", "window_material_type",
  "window_treatment_type", "furnished", "paint_condition", "flooring_wear", "clutter_level",
  "visible_damage", "countertop_material", "cabinet_style", "fixture_finish_quality", "design_style",
  "natural_light_quality", "decor_elements", "pool_type", "pool_equipment", "spa_type",
  "safety_features", "view_type", "lighting_features", "condition_issues", "pool_condition",
  "pool_surface_type", "pool_water_quality",
];
function layout(name, fields) {
  const o = { ...base(cur.source_http_request) };
  LAYOUT_NULLS.forEach((k) => (o[k] = null));
  write(name, Object.assign(o, fields));
}

const isResidentialMethod = (d) => /^(R|M|MF|A|ADD|DET)/.test((d.ImprvDetMethCode && d.ImprvDetMethCode.Code) || "");
let buildingNo = 0;
let topIndex = 0;
const unmappedDetail = new Set();
improvements.forEach((imp, i) => {
  const details = imp.Details || [];
  const hasMain = details.some((d) => d.IsMainArea);
  let parent = null;
  let child = 0;
  if (hasMain) {
    buildingNo += 1;
    topIndex += 1;
    parent = `layout_${topIndex}`;
    const main = details.filter((d) => d.IsMainArea);
    const living = details.filter((d) => LIVING[d.ImprvDetTypeCode.Code] && isResidentialMethod(d));
    const years = main.filter((d) => d.YearBuilt > 0).map((d) => d.YearBuilt);
    const livable = living.reduce((s, d) => s + (num(d.ImprvDetArea) || 0), 0);
    layout(parent, {
      space_type: "Building",
      space_type_index: String(topIndex),
      size_square_feet: main.reduce((s, d) => s + (num(d.ImprvDetArea) || 0), 0) || null,
      is_finished: livable > 0,
      is_exterior: false,
      building_number: buildingNo,
      built_year: years.length ? Math.min(...years) : null,
      livable_area_sq_ft: livable > 0 ? Math.round(livable) : null,
      total_area_sq_ft: Math.round(details.reduce((s, d) => s + (num(d.ImprvDetArea) || 0), 0)) || null,
    });
  }
  details.forEach((d) => {
    const code = d.ImprvDetTypeCode.Code;
    const m = SPACE[code];
    if (!m) {
      if (!d.IsMainArea && !{ ASP: 1, CON: 1 }[code]) unmappedDetail.add(`${code}|${d.ImprvDetTypeCode.Description}`);
      return;
    }
    let name;
    let index;
    if (parent) {
      child += 1;
      name = `${parent}_${child}`;
      index = `${topIndex}.${child}`;
    } else {
      topIndex += 1;
      name = `layout_${topIndex}`;
      index = String(topIndex);
    }
    const area = num(d.ImprvDetArea);
    layout(name, {
      space_type: m[0],
      space_type_index: index,
      size_square_feet: area && area > 1 ? area : null,
      is_finished: m[1],
      is_exterior: m[2],
      floor_level: LIVING[code] || null,
      built_year: d.YearBuilt > 0 ? d.YearBuilt : null,
      livable_area_sq_ft: m[0] === "Living Area" && area > 1 ? Math.round(area) : null,
    });
    if (parent) rel("layout_has_layout", parent, name);
  });
});
if (unmappedDetail.size) warn(`improvement detail codes without a layout space type: ${[...unmappedDetail].join(", ")}`);

if (improved) {
  const mainDetails = mainImp ? mainImp.Details || [] : [];
  const area = (codes) =>
    mainDetails.filter((d) => codes.includes(d.ImprvDetTypeCode.Code) && isResidentialMethod(d))
      .reduce((s, d) => s + (num(d.ImprvDetArea) || 0), 0);
  const base1 = area(["LA"]);
  const upper = area(["LA2", "LA3"]);
  const s = { ...base(cur.source_http_request) };
  [
    "architectural_style_type", "attachment_type", "exterior_wall_material_primary",
    "exterior_wall_material_secondary", "exterior_wall_condition", "exterior_wall_insulation_type",
    "flooring_material_primary", "flooring_material_secondary", "subfloor_material", "flooring_condition",
    "interior_wall_structure_material", "interior_wall_surface_material_primary",
    "interior_wall_surface_material_secondary", "interior_wall_finish_primary",
    "interior_wall_finish_secondary", "interior_wall_condition", "roof_covering_material",
    "roof_underlayment_type", "roof_structure_material", "roof_design_type", "roof_condition",
    "roof_age_years", "gutters_material", "gutters_condition", "roof_material_type", "foundation_type",
    "foundation_material", "foundation_waterproofing", "foundation_condition", "ceiling_structure_material",
    "ceiling_surface_material", "ceiling_insulation_type", "ceiling_height_average", "ceiling_condition",
    "exterior_door_material", "interior_door_material", "window_frame_material", "window_glazing_type",
    "window_operation_type", "window_screen_material", "primary_framing_material",
    "secondary_framing_material", "structural_damage_indicators",
  ].forEach((k) => (s[k] = null));
  s.number_of_buildings = buildingNo || null;
  const stories = mainImp ? num(mainImp.Stories) : null;
  s.number_of_stories = stories && stories > 0 ? stories : null;
  s.finished_base_area = base1 > 0 ? Math.round(base1) : null;
  s.finished_upper_story_area = upper > 0 ? Math.round(upper) : null;
  write("structure", s);
  rel("property_has_structure", "property", "structure"); // not auto-linked by the CLI
}

// ---------- parties ----------
const COMPANY = /\b(L ?L ?C|INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|L ?P|LTD|LLP|PLLC|TRUST|TRUSTEES?|TR|ESTATE|EST|BANK|ASSN|ASSOCIATION|ASSOC|CHURCH|IGLESIA|IGLECIA|MINISTRIES|MINISTRY|CITY|COUNTY|STATE|ISD|DISTRICT|AUTHORITY|HOMES|PROPERTIES|PROPERTY|INVESTMENTS?|HOLDINGS?|PARTNERS|PARTNERSHIP|VENTURES?|GROUP|FOUNDATION|SOCIETY|UNIVERSITY|COLLEGE|SCHOOL|HOSPITAL|FUND|LIVING|SERVICES|ENTERPRISES|DEVELOPMENT|BUILDERS|REALTY|MANAGEMENT|CAPITAL|FEDERAL|NATIONAL|USA|HOA|OWNERS|BLT|BOTTLING|BEVERAGES|JV|PC|PTSHP|LLLP|LLLC|FSB|TRST|TRSTE|MGMT|SVCS|CTR|INTL|CHRCH)\b/;
// Conversion-run change: JV, PC, PTSHP, LLLP, LLLC, FSB, TRST, TRSTE, MGMT, SVCS, CTR, INTL and
// CHRCH added (whole words; see CHANGES.md). Not added: PA, LC (initials in captured person
// names), NA, DEV (name parts), DBA (a person doing business as), ETAL (stripped as a suffix).
const SUFFIX = { JR: "Jr.", SR: "Sr.", II: "II", III: "III", IV: "IV" };
const NAME_RE = /^[A-Z][a-z]*([ \-',.][A-Za-z][a-z]*)*$/;
// Conversion-run change: the lexicon pattern of person.middle_name.
const MIDDLE_RE = /^[A-Z][a-zA-Z\s\-',.]*$/;

// Conversion-run change: a party's name text before it is split into name tokens. Removes
// control characters, parenthetical notes ("(MINOR)", "(DECD)", "(NEE GUTIERREZ)", "(EDDIE)")
// and an unclosed "(" with everything after it in this party, then collapses spaces.
// Used for person parsing only; a party kept as a company keeps its text unchanged.
function personText(part) {
  let t = String(part).replace(/[\u0000-\u001f\u007f-\u009f]/g, " ");
  let prev;
  do { prev = t; t = t.replace(/\([^()]*\)/g, " "); } while (t !== prev);
  t = t.replace(/\(.*$/, " ").replace(/\)/g, " ");
  return t.replace(/\s+/g, " ").trim();
}

function personFrom(tokens, sharedLast) {
  let suffix = null;
  tokens = tokens.filter((t) => {
    if (SUFFIX[t] && !suffix) { suffix = SUFFIX[t]; return false; }
    return true;
  });
  const initial = (t) => /^[A-Z]\.?$/.test(t || "");
  let last, given;
  if (sharedLast) { last = sharedLast; given = tokens; }
  // "FIRST M LAST" (some deed rows) vs BCAD's usual "LAST FIRST M"
  else if (tokens.length === 3 && initial(tokens[1]) && !initial(tokens[2])) { last = tokens[2]; given = tokens.slice(0, 2); }
  else { last = tokens[0]; given = tokens.slice(1); }
  if (!last || !given.length) return null;
  // Conversion-run change: ownership designations printed after a name ("L/E" life estate,
  // "C/S", ...) are not name parts; keep them out of middle_name (the lexicon pattern rejects "/").
  given = [given[0], ...given.slice(1).filter((t) => !t.includes("/"))];
  const p = {
    first_name: titleWord(given[0]),
    last_name: last.split(" ").map(titleWord).join(" "),
    middle_name: given.length > 1 ? given.slice(1).map(titleWord).join(" ") : null,
    suffix_name: suffix,
  };
  if (!NAME_RE.test(p.first_name) || !NAME_RE.test(p.last_name)) return null;
  // Conversion-run change: a middle name that is empty or still fails the lexicon pattern is
  // left out (null); the person is kept.
  if (p.middle_name !== null && !MIDDLE_RE.test(p.middle_name)) {
    warn(`middle name left out (fails the lexicon pattern): ${JSON.stringify(p.middle_name)}`);
    p.middle_name = null;
  }
  return p;
}

// "LAST, FIRST M & FIRST2 M2", "LAST FIRST M & LAST2 FIRST2 M2", "NAME &" (truncated)
function parseParties(raw) {
  let s = clean(raw);
  if (!s) return [];
  s = s.replace(/\s+(ET\s?AL|ET\s?UX|ET\s?VIR)\b\.?/g, "").replace(/[&\-,]\s*$/, "").trim();
  if (!s) return [];
  if (COMPANY.test(s) || /\d/.test(s)) return [{ kind: "company", name: s }];
  const parts = s.split(/\s*&\s*/).filter(Boolean);
  const out = [];
  let firstLast = null;
  parts.forEach((part, idx) => {
    let tokens;
    let shared = null;
    const text = personText(part);
    if (text.includes(",")) {
      const [l, g] = text.split(/\s*,\s*/, 2);
      tokens = [l].concat((g || "").split(" ").filter(Boolean));
    } else {
      tokens = text.split(" ").filter(Boolean);
      // after "&": 1-2 tokens are given names sharing the first party's surname
      // unless the part's first token carries the surname itself ("SMITH-JONES MARY")
      if (idx > 0 && firstLast && tokens.length <= 2 && !tokens[0].split("-").includes(firstLast)) shared = firstLast;
    }
    const p = personFrom(tokens, shared);
    if (p) {
      if (idx === 0) firstLast = tokens[0];
      out.push({ kind: "person", ...p });
    } else {
      out.push({ kind: "company", name: part });
      warn(`name not parsable as a person, kept as company: ${part}`);
    }
  });
  return out;
}

const partyFiles = {};
let personN = 0;
let companyN = 0;
function partyFile(party, req) {
  const key = party.kind === "person"
    ? `p|${party.first_name}|${party.middle_name || ""}|${party.last_name}|${party.suffix_name || ""}`
    : `c|${party.name}`;
  if (partyFiles[key]) return partyFiles[key];
  let name;
  if (party.kind === "person") {
    name = `person_${++personN}`;
    write(name, {
      ...base(req),
      birth_date: null,
      first_name: party.first_name,
      last_name: party.last_name,
      middle_name: party.middle_name,
      prefix_name: null,
      suffix_name: party.suffix_name,
      us_citizenship_status: null,
      veteran_status: null,
    });
  } else {
    name = `company_${++companyN}`;
    write(name, { ...base(req), name: party.name, sunbiz_document_number: null });
  }
  partyFiles[key] = { name, kind: party.kind };
  return partyFiles[key];
}

// Current owner of record (skipped when BCAD marks the owner confidential, Tax Code 25.025).
const O = D.Owner || {};
const confidential = O.ConfidentialFlag === "T" || O.WebSuppression === "Y";
if (!confidential && clean(O.FullName)) {
  let names = clean(O.FullName);
  const lines = [O.AddressLine1, O.AddressLine2, O.AddressLine3].map(clean);
  // BCAD continues a joint owner name on AddressLine1 when FullName ends with "&".
  if (/&$/.test(names) && lines[0] && !/\d/.test(lines[0])) {
    names = `${names} ${lines[0]}`;
    lines[0] = null;
  }
  const owners = Array.isArray(D.UdiOwners) && D.UdiOwners.length
    ? D.UdiOwners.flatMap((u) => parseParties(u.FullName || u.OwnerName))
    : parseParties(names);
  const zip = /^(\d{5})(?:-?(\d{4}))?$/.exec(clean(O.AddressZip) || "");
  const city = clean(O.AddressCity);
  const st = clean(O.AddressState);
  const street = lines.filter(Boolean).join(", ");
  const country = clean(O.CountryCode);
  // The owner's only County-group edge here is its mailing address (person|company_has_property
  // is not expressible in scripts mode), so an owner without one is not written: a file no
  // relationship reaches fails validation. Owners that are also deed grantees are written there.
  const ownerFiles = street || city ? owners.map((p) => partyFile(p, cur.source_http_request)) : [];
  if (ownerFiles.length) {
    const tail = [city, [st, zip ? zip[0] : clean(O.AddressZip)].filter(Boolean).join(" ")].filter(Boolean).join(", ");
    write("mailing_address", {
      ...base(cur.source_http_request),
      unnormalized_address: [street, tail, country && country !== "US" ? country : null].filter(Boolean).join(", "),
      city_name: city && /^[A-Z\s\-']+$/.test(city) ? city : null,
      state_code: st && /^[A-Z]{2}$/.test(st) ? st : null,
      postal_code: zip ? zip[1] : null,
      plus_four_postal_code: zip && zip[2] ? zip[2] : null,
      country_code: country || null,
    });
    ownerFiles.forEach((f) => rel(`${f.kind}_has_mailing_address`, f.name, "mailing_address"));
  }
}

// ---------- sales history from BCAD deed history ----------
const DEED_TYPE = {
  WD: "Warranty Deed", GWD: "Warranty Deed", SWD: "Special Warranty Deed", QC: "Quitclaim Deed",
  QCD: "Quitclaim Deed", STD: "Trustee's Deed", TD: "Trustee's Deed", TRD: "Trustee's Deed",
  SHD: "Sheriff's Deed", CD: "Correction Deed", GD: "Gift Deed", TOD: "Transfer on Death Deed",
  DIL: "Deed in Lieu of Foreclosure", EXD: "Personal Representative Deed",
};
const SALE_TYPE = {
  STD: "TrusteeNonJudicialForeclosureSale", TD: "TrusteeNonJudicialForeclosureSale",
  TRD: "TrusteeNonJudicialForeclosureSale", SHD: "TrusteeJudicialForeclosureSale", EXD: "ProbateSale",
};
const deedsCap = input.deeds;
const deeds = (deedsCap && Array.isArray(deedsCap.response) ? deedsCap.response : [])
  .slice()
  .sort((a, b) => (b.seq_num || 0) - (a.seq_num || 0)); // seq_num 0 is the most recent
const unmappedDeed = new Set();
deeds.forEach((d, i) => {
  const n = i + 1;
  const code = clean(d.deed_type_cd) || "";
  const req = deedsCap.source_http_request;
  const sh = { ...base(req), ownership_transfer_date: isoDate(d.deed_dt) };
  if (SALE_TYPE[code]) sh.sale_type = SALE_TYPE[code];
  write(`sales_history_${n}`, sh);
  const deed = { ...base(req) };
  if (DEED_TYPE[code]) deed.deed_type = DEED_TYPE[code];
  else if (code) unmappedDeed.add(`${code}|${clean(d.deed_type_desc)}`);
  const book = clean(d.deed_book_id);
  const page = clean(d.deed_book_page);
  const inst = clean(d.deed_num);
  if (book) deed.book = book;
  if (page) deed.page = page;
  if (inst && inst !== "0") deed.instrument_number = inst;
  write(`deed_${n}`, deed);
  rel("sales_history_has_deed", `sales_history_${n}`, `deed_${n}`);
  parseParties(d.grantee).forEach((p) => {
    const f = partyFile(p, req);
    rel(`sales_history_has_${f.kind}`, `sales_history_${n}`, f.name);
  });
});
if (unmappedDeed.size) warn(`deed type codes without a lexicon deed_type: ${[...unmappedDeed].join(", ")}`);

// ---------- tax per year (2021-2026) ----------
function jurisdictionType(name) {
  const n = (name || "").toUpperCase();
  if (n === "BEXAR COUNTY" || /^BEXAR CO RD/.test(n)) return "County";
  if (/^(CITY|TOWN|VILLAGE) OF\b/.test(n)) return "Municipal";
  if (/\bISD\b/.test(n)) return "Independent School District";
  if (/COLLEGE/.test(n)) return "Community College District";
  if (/UNIVERSITY HEALTH|HOSPITAL/.test(n)) return "Hospital District";
  if (/RIVER AUTH|WATER|WCID/.test(n)) return "Water District";
  if (/EMERG(ENCY)? DIST|\bESD\b/.test(n)) return "Fire District";
  if (/\bMUD\b|UTILITY/.test(n)) return "Utility District";
  if (/TIF|TIRZ|IMPROVEMENT DISTRICT|\bPID\b/.test(n)) return "Improvement District";
  warn(`unmapped taxing entity type: ${name}`);
  return null;
}
const EXEMPTION_TYPE = { HS: "Homestead", OV65: "Senior", OV65S: "Senior", DP: "Wid/Vet/Dis", DPS: "Wid/Vet/Dis" };
// Tax Office levy pages use their own codes for the same exemptions. CAP (homestead cap) and
// NCAP (non-homestead cap) are value limits, not exemptions, and are left out.
// VTX and DRH are read from side-by-side years (BCAD DVHS <-> VTX, DP <-> DRH on the same
// account and year, 2026-11-26 parity set); DEF is a tax deferral.
const TAX_OFFICE_TYPE = { HOM: "Homestead", O65: "Senior", DIS: "Wid/Vet/Dis", DP: "Wid/Vet/Dis", VET: "Wid/Vet/Dis",
  VTX: "Wid/Vet/Dis", DRH: "Wid/Vet/Dis" };
const TAX_OFFICE_NOT_EXEMPTION = new Set(["CAP", "NCAP", "DEF"]);
const exemptionType = (c) => EXEMPTION_TYPE[c] || TAX_OFFICE_TYPE[c] || (/^DV/.test(c) ? "Wid/Vet/Dis" : null);
const juris = {};
let jurisN = 0;
const unmappedExempt = new Set();
// Tax Office levy page (attached before transform by attach_taxoffice.py, when that track has
// it): per year the Exemptions cell lists the exemption codes the Tax Office applied.
// Conversion-run change (2026-11-27, approved): taxoffice_levy may instead carry
// {source_http_request, page_sha256, levy_text}, where levy_text is the page already stripped and
// sliced exactly as below (extracted on the laptop from every READY page; the raw pages are 11 GB).
// It is used in place of the stripped page; the slice and everything after it are unchanged, and
// re-slicing an already sliced text yields the same text.
function taxOfficeCodes() {
  const lv = input.taxoffice_levy;
  let t;
  if (lv && typeof lv.levy_text === "string") t = lv.levy_text;
  else {
    const page = lv && lv.response;
    if (typeof page !== "string") return {};
    t = page.replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>/gi, "");
    t = t.replace(/<[^>]+>/g, "|").replace(/&nbsp;/g, " ").replace(/&amp;/g, "&").replace(/\s+/g, " ").replace(/\|[\s|]*\|/g, "|");
  }
  const a = t.search(/\|\s*Year\s*\|\s*Market Value\s*\|/);
  const b = t.search(/\|\s*Roll Year\s*\|/);
  const block = t.slice(a < 0 ? 0 : a, b < 0 ? undefined : b);
  const out = {};
  const re = /\|\s*(\d{4})\s*\|\s*(\$[\d,.]+)\s*\|(?:\s*([^|$]*?)\s*\|)?\s*(\$[\d,.]+)\s*\|/g;
  let m;
  while ((m = re.exec(block))) {
    out[Number(m[1])] = (m[3] || "").split(/[\s,/]+/).map((c) => c.trim()).filter((c) => c && !TAX_OFFICE_NOT_EXEMPTION.has(c));
  }
  return out;
}
const TAX_OFFICE = taxOfficeCodes();
const rollHistory = {};
(D.RollHistory || []).forEach((h) => { rollHistory[h.Year] = h; });
let lightYearsWithoutCodes = 0;

// One view per tax year. full: that year's detail (Values, TaxingJurisdictions, Exemptions).
// light: values from the current detail's RollHistory (not its TaxableValue, a sum over all
// units), per-unit rows (taxable value, rate, freeze) from property-taxing-jurisdiction-and-rate,
// exemption codes from the Tax Office levy page for that year if attached, otherwise none.
function yearView(y) {
  const d = input[`detail_${y}`];
  if (d) {
    const r = d.response;
    const v = r.Values || {};
    if (v.Year !== y || v.Market == null) { warn(`detail_${y} carries no roll values`); return null; }
    return {
      req: d.source_http_request, market: num(v.Market), assessed: num(v.AssessedValue),
      land: (num(v.LandHstdValue) || 0) + (num(v.LandNonHstdValue) || 0),
      building: (num(v.ImprvHstdValue) || 0) + (num(v.ImprvNonHstdValue) || 0),
      capLoss: num(v.HsCapLoss), ag: num(v.AgMarket) > 0 ? num(v.AgUseValue) : undefined,
      rows: (r.TaxingJurisdictions || {}).Details || [],
      codes: [...new Set((r.Exemptions || []).map((e) => clean(e.ExemptionTypeCode)).filter(Boolean))],
    };
  }
  const l = input[`rate_${y}`];
  const h = rollHistory[y];
  if (!l || !Array.isArray(l.response)) return null;
  if (!h || h.MarketValue == null) { warn(`rate_${y} without a RollHistory entry for ${y}`); return null; }
  const codes = TAX_OFFICE[y];
  if (!codes) lightYearsWithoutCodes += 1;
  return {
    req: l.source_http_request, market: num(h.MarketValue), assessed: num(h.AssessedValue),
    land: num(h.LandValue) || 0, building: num(h.ImprovementValue) || 0,
    capLoss: num(h.HomesteadCap), ag: num(h.AgUseValue) > 0 ? num(h.AgUseValue) : undefined,
    rows: l.response, codes: codes || [],
  };
}

TAX_YEARS.forEach((y) => {
  const view = yearView(y);
  if (!view) return;
  const cap = { source_http_request: view.req };
  const rows = view.rows.filter((t) => num(t.tax_rate) > 0);
  let yearly = 0;
  const lines = rows.map((t) => {
    const raw = round2((num(t.taxable_val) || 0) * num(t.tax_rate) / 100);
    const frozen = t.use_freeze === "T" && t.freeze_ceiling != null ? Math.min(raw, num(t.freeze_ceiling)) : raw;
    yearly += frozen;
    return { t, type: jurisdictionType(t.entity_file_as_name) };
  });
  const one = (pred) => {
    const m = lines.filter(pred);
    return m.length === 1 ? num(m[0].t.taxable_val) : undefined;
  };
  const county = lines.find((l) => clean(l.t.entity_file_as_name) === "BEXAR COUNTY");
  const tax = {
    ...base(cap.source_http_request),
    tax_year: y,
    period_start_date: `${y}-01-01`,
    period_end_date: `${y}-12-31`,
    property_market_value_amount: view.market,
    property_assessed_value_amount: view.assessed,
    property_land_amount: view.land,
    property_building_amount: view.building,
    monthly_tax_amount: null,
    yearly_tax_amount: rows.length ? round2(yearly) : null,
    millage_rate: rows.length ? Math.round(rows.reduce((s, t) => s + num(t.tax_rate) * 10, 0) * 1e6) / 1e6 : null,
  };
  if (view.capLoss != null) tax.homestead_cap_loss_amount = view.capLoss;
  if (view.ag !== undefined) tax.agricultural_valuation_amount = view.ag;
  if (county) {
    tax.property_taxable_value_amount = num(county.t.taxable_val);
    tax.county_taxable_value_amount = num(county.t.taxable_val);
    tax.property_exemption_amount = Math.max(0, (num(county.t.assessed_val) || 0) - (num(county.t.taxable_val) || 0));
  }
  const add = (k, val) => { if (val !== undefined && val !== null) tax[k] = val; };
  add("city_taxable_value_amount", one((l) => l.type === "Municipal"));
  add("school_taxable_value_amount", one((l) => l.type === "Independent School District"));
  add("college_taxable_value_amount", one((l) => l.type === "Community College District"));
  add("hospital_taxable_value_amount", one((l) => l.type === "Hospital District"));
  write(`tax_${y}`, tax);

  const codes = view.codes;
  codes.filter((c) => !exemptionType(c)).forEach((c) => unmappedExempt.add(c));
  const mapped = [...new Set(codes.map(exemptionType).filter(Boolean))];
  lines.forEach(({ t, type }) => {
    const cd = clean(t.entity_cd);
    if (!juris[cd]) {
      juris[cd] = `tax_jurisdiction_${++jurisN}`;
      write(juris[cd], { ...base(cap.source_http_request), jurisdiction_name: clean(t.entity_file_as_name), jurisdiction_type: type });
    }
    rel("tax_has_tax_jurisdiction", `tax_${y}`, juris[cd]);
    const exempt = Math.max(0, (num(t.assessed_val) || 0) - (num(t.taxable_val) || 0));
    const line = `tax_exemption_${y}_${cd.replace(/[^A-Za-z0-9]/g, "_")}`;
    write(line, {
      ...base(cap.source_http_request),
      tax_year: y,
      tax_rate: num(t.tax_rate),
      taxable_value_amount: num(t.taxable_val),
      exemption_value: exempt,
      exemption_type: exempt > 0 && mapped.length === 1 ? mapped[0] : null,
    });
    rel("tax_jurisdiction_has_tax_exemption", juris[cd], line);
  });
});
if (lightYearsWithoutCodes) warn(`light tax years without exemption codes (no Tax Office levy row): ${lightYearsWithoutCodes}`);
if (unmappedExempt.size) warn(`exemption codes without a lexicon exemption_type: ${[...unmappedExempt].join(", ")}`);

if (warnings.length) console.error(`[bexar-bcad ${rid}] ${warnings.join(" | ")}`);
