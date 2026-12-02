// Staged first-permit sources -> Property Improvement data group (Transform v2 handler).
//
//   elephant-cli transform --input-zip <propId>.zip --transform-zip pi.zip \
//     --data-group "Property Improvement" --output-zip pi.zip
//
// Input captures (../build): `permits` = the linked records of one BCAD property, in the common
// shape of lib/sources.py ({source, jurisdiction, source_record_id, permit_number, fields,
// source_http_request}); `property` = the published County `property` record, unchanged.
// Every input record becomes property_improvement_<i> in input order (../build has already scoped
// and deduped them; ../lib/set_rid.py relies on this order). Nothing is inferred: a type, action,
// status or date is written only when the source prints it. No person, phone or contractor text
// reaches this handler.

export const config = { timeoutMs: 60000 };

const up = (s) => String(s ?? "").toUpperCase().replace(/\s+/g, " ").trim();
const isoDate = (s) => (/^\d{4}-\d{2}-\d{2}$/.test(String(s ?? "")) ? s : null);
export function mdyToIso(raw) {
  const m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(String(raw ?? "").trim());
  return m ? `${m[3]}-${m[1].padStart(2, "0")}-${m[2].padStart(2, "0")}` : null;
}
const epochUtcDate = (ms) => (typeof ms === "number" ? new Date(ms).toISOString().slice(0, 10) : null);

// First matching rule wins. [regex, improvement_type, improvement_action]
function firstType(text, rules) {
  for (const [re, t, a] of rules) if (re.test(text)) return [t, a ?? null];
  return [null, null];
}

// Trade words printed in Olmos Park fee names, Balcones Heights categories and China Grove descriptions.
const TRADE_RULES = [
  [/\bDEMO(LITION)?\b/, "Demolition", "Remove"],
  [/RE-?ROOF|\bROOF/, "Roofing", null],
  [/FIRE SPRINKLER|FIRE SUPPRESSION|FIRE ALARM/, "FireProtectionSystem", null],
  [/IRRIGATION|BACKFLOW/, "LandscapeIrrigation", null],
  [/WATER WELL/, "WellPermit", null],
  [/PLUMBING|WATER HEATER|SHOWER PAN|TOP OUT/, "Plumbing", null],
  [/\bGAS\b/, "GasInstallation", null],
  [/HVAC|MECHANICAL|\bA\/C\b/, "MechanicalHVAC", null],
  [/ELECTRICAL/, "Electrical", null],
  [/FENCE|RETAINING WALL/, "Fencing", null],
  [/\bTREE\b/, "VegetationRemoval", null],
  [/RIGHT OF WAY/, "RightOfWayPermit", null],
  [/ACCESSORY BUILDING|\bSHED\b|DECK|PATIO|CANOPY|FOUNDATION|FRAMING|INSULATION|^CONSTRUCTION$|BUILDING (PERMIT|INSPECTION|FINAL)/, "GeneralBuilding", null],
];
const ACTION_RULES = [[/\bREPAIR\b/, "Repair"], [/\bNEW\b/, "New"], [/REMODEL|ALTERATION|FINISHOUT/, "Alteration"]];
const actionOf = (text) => (ACTION_RULES.find(([re]) => re.test(text)) ?? [null, null])[1];

// One trade only when every printed name that states a trade states the same one.
function singleTrade(names) {
  const found = new Map();
  for (const n of names) {
    const [t, a] = firstType(up(n), TRADE_RULES);
    if (t) found.set(t, a);
  }
  return found.size === 1 ? [...found.entries()][0] : [null, null];
}

function base(rec) {
  return {
    source_http_request: rec.source_http_request,
    request_identifier: rec.source_record_id,
    permit_number: rec.permit_number ?? null,
    improvement_type: null,
    improvement_status: null,
    completion_date: null,
    contractor_type: null,
  };
}

const TWDB_WORK = { "NEW WELL": "New", REPLACEMENT: "Replacement", DEEPENING: "Alteration", RECONDITIONING: "Repair" };
const ROW_TYPE = { driveway: "DrivewayPermit", sidewalk: "RightOfWayPermit", service_connection: "UtilitiesConnection" };
const ROW_STATUS = { ISSUED: "Permitted", "ISSUED WITH LOR": "Permitted", "ISSUED WITH LOV": "Permitted", CLOSED: "Completed" };
const UC_TYPE = [
  [/NEW RESIDENTIAL CONSTRUCTION/, "ResidentialConstruction", "New"],
  [/NEW COMMERCIAL|COMMERCIAL ADDITION OR ALTERATION|NEW COMMERCIAL TENANT/, "CommercialConstruction", null],
  [/FIRE ALARM|FIRE SUPPRESSION/, "FireProtectionSystem", null],
  [/IRRIGATION|BACKFLOW/, "LandscapeIrrigation", null],
  [/MECHANICAL/, "MechanicalHVAC", null],
  [/ELECTRICAL/, "Electrical", null],
  [/PLUMBING/, "Plumbing", null],
];
const UC_STATUS = { ISSUED: "Permitted", CLOSED: "Completed" }; // only issued permits reach here

// Leon Valley report "Project Type" text (PDF text can interleave a business name, e.g. "Plumbing CASA
// MECHANICAL SERVICES", so the printed permit type is matched first and trade words in names come last).
const LV_RULES = [
  [/DEMOLITION/, "Demolition", "Remove"],
  [/SEWER AND .*TRENCH/, "Plumbing", null],
  [/IRRIGATION/, "LandscapeIrrigation", null],
  [/^FIRE\b|SPRINKLER/, "FireProtectionSystem", null],
  [/ROOF PERMIT/, "Roofing", null],
  [/FOUNDATION REPAIR/, "GeneralBuilding", "Repair"],
  [/NEW (CENTURY )?.*CONSTRUCTION.*\(RESIDENTIAL\)/, "ResidentialConstruction", "New"],
  [/NEW CONSTRUCTION.*\(COMMERCIAL\)/, "CommercialConstruction", "New"],
  [/NEW CONSTRUCTION/, "GeneralBuilding", "New"],
  [/REMODEL/, "GeneralBuilding", "Alteration"],
  [/SOLAR/, "Solar", null],
  [/ELECTRICAL/, "Electrical", null],
  [/^GAS PERMIT|\bGAS PERMIT\b/, "GasInstallation", null],
  [/PLUMBING/, "Plumbing", null],
  [/MECHANICAL/, "MechanicalHVAC", null],
  [/FENCE/, "Fencing", null],
  [/DRIVEWAY/, "DrivewayPermit", null],
  [/UTILITY CONSTRUCTION/, "UtilitiesConnection", null],
];

// MGO Connect work types of the six cities (Live Oak "Plumbing Only", Alamo Heights "Stand-Alone Trade -
// Mechanical (R)", Terrell Hills "Roof Permit", Windcrest "Foundation-R", Shavano Park "HVAC (C)", Olmos Park
// "HVAC Work Only (R)", Hill Country Village "NSFR"; its "Sprinkler" rows are all fire sprinklers, "Additions/Remodel" is
// either). Rows the sender marks scope "demolition" (hand-read structure demolitions in Olmos Park "Remove" and Hill Country
// Village "Demo") are Demolition / Remove whatever the work type says.
// (C) / -C marks a commercial record. Mixed or unspecific types ("Other No Fee, HVAC, EL, PL, GAS",
// "New", "Flatwork", "Sidewalks", "Landscape") get no type.
const MGO_RULES = [
  [/^OTHER\b|^NEW$|FLATWORK|SIDEWALK|^LANDSCAPE|^ADDITIONS\/REMODEL$/, null, null],
  [/DEMOLITION/, "Demolition", "Remove"],
  // Leon Valley: "(Residential)"/"(Commercial)" suffixes, its finish-out/remodel types name both kinds of building
  [/^BUILDING - NEW CONSTRUCTION \(RESIDENTIAL\)$/, "ResidentialConstruction", "New"],
  [/^BUILDING - REMODEL \(COMMERCIAL\)$/, "CommercialConstruction", "Alteration"],
  [/^REMODELS, FINISH-OUTS, & ADDITIONS .*\(RESIDENTIAL\)$/, "GeneralBuilding", "Alteration"],
  [/^ALTERNATE FIRE PROTECTION|^FIRE - (HOOD SUPPRESSION|UNDERGROUND FIRE)/, "FireProtectionSystem", null],
  [/^FIRE - VENTILATION HOOD/, "MechanicalHVAC", null],
  [/^(CARPORT|CONCRETE SLAB|SHED) \(RESIDENTIAL\)$/, "GeneralBuilding", null],
  [/NEW SFR|^NSFR$|SINGLE FAMILY|NEW CONSTRUCTION ?-R$|NEW CONSTRUCTION BUILDING PERMIT \(R\)/, "ResidentialConstruction", "New"],
  [/NEW CONSTRUCTION ?(\(COMMERCIAL\)|- SHELL|-C$)|NEW CONSTRUCTION BUILDING PERMIT \(C\)/, "CommercialConstruction", "New"],
  [/FINISH ?-?OUT|TENANT|REMODEL(\/ALTERATIONS)? ?(\(C\)|-C$)/, "CommercialConstruction", "Alteration"],
  [/ADDITION/, "BuildingAddition", "Addition"],
  [/POOL|\bSPA\b/, "PoolSpaInstallation", null],
  [/ROOF/, "Roofing", null],
  [/FIRE (ALARM|SPRINKLER|LINE)|FIRE EXTINGUISHING|^SPRINKLER$/, "FireProtectionSystem", null],
  [/IRRIGATION/, "LandscapeIrrigation", null],
  [/SOLAR/, "Solar", null],
  [/WINDOW/, "ExteriorOpeningsAndFinishes", "Replacement"],
  [/FENCE|GATE PERMIT|RETAINING WALL/, "Fencing", null],
  [/FOUNDATION/, "GeneralBuilding", "Repair"],
  [/DRIVEWAY/, "DrivewayPermit", null],
  [/PLUMBING|SEWER|SEPTIC|WATER HEATER|WATER SOFTENER/, "Plumbing", null],
  [/WATER WELL/, "WellPermit", null],
  [/GENERATOR/, "Electrical", null], // Olmos Park "Electric Generator / Natural Gas (R)" is the generator install
  [/\bGAS\b/, "GasInstallation", null],
  [/HVAC|MECHANICAL/, "MechanicalHVAC", null],
  [/ELECTRIC|GENERATOR/, "Electrical", null],
  [/ACCESSORY|DECK|PATIO|ARBOR|CABANA|OUTDOOR KITCHEN|PORTABLE BUILDING|GARAGE PERMIT|SPORT COURT|^BUILDING \(|IMPROVEMENTS|REMODEL/, "GeneralBuilding", null],
  [/PARKING LOT/, "SiteDevelopment", null],
];
// Lytle CivicGov permit types (demolition types are not mapped: no description to apply the strict demolition rule to)
const LYTLE_TYPE = [
  [/^RESIDENTIAL - NEW$/, "ResidentialConstruction", "New"],
  [/^COMMERCIAL - NEW$/, "CommercialConstruction", "New"],
  [/ADDITION$/, "BuildingAddition", "Addition"],
  [/REMODEL$/, "CommercialConstruction", "Alteration"],
  [/REPAIR$/, "GeneralBuilding", "Repair"],
  [/ELECTRICAL$/, "Electrical", null],
  [/ROOFING$/, "Roofing", null],
];
// Helotes (Oracle 2026-12-01): "Issued" -> Permitted, "Closed (Completed)" -> Completed (no completion date printed)
const MGO_STATUS = { "PERMIT ISSUED": "Permitted", "PROJECT CLOSED/COMPLETE": "Completed", ISSUED: "Permitted", "CLOSED (COMPLETED)": "Completed" };

// City of Converse SmartGov application types; the search ran on IssuedOn days, so `issued` is the issue date.
const CONVERSE_STATUS = { ISSUED: "Permitted", ACTIVE: "Permitted", "IN PROGRESS": "InProgress", FINALED: "Completed",
  FINAL: "Completed", COMPLETE: "Completed", COMPLETED: "Completed" }; // Closed and Expired: issued (IssuedOn), outcome unknown

const MAPPERS = {
  "converse-smartgov": (rec, out) => {
    const t = up(rec.fields.app_type);
    [out.improvement_type, out.improvement_action] = firstType(t, MGO_RULES);
    if (!out.improvement_action && out.improvement_type) out.improvement_action = actionOf(t);
    out.improvement_status = CONVERSE_STATUS[up(rec.fields.status)] ?? null;
    out.permit_issue_date = mdyToIso(rec.fields.issued) ?? isoDate(rec.fields.issued);
    out.permit_required = true;
  },
  // Hollywood Park Project Master Report: "<project description> / <work segment>"; the date is the printed issue date
  "hollywood-park-report": (rec, out) => {
    const t = up(rec.fields.type);
    [out.improvement_type, out.improvement_action] = /AEROBIC/.test(t) ? ["Plumbing", null]
      : /\bSHED\b|DECK|PATIO/.test(t) ? ["GeneralBuilding", null] : firstType(t, MGO_RULES);
    if (!out.improvement_action && out.improvement_type) out.improvement_action = actionOf(t);
    out.permit_issue_date = isoDate(rec.fields.issued);
    out.permit_required = true;
  },
  // MGO Connect search results; only issued rows reach here (lib/sources.py). No issue date is printed.
  "mgo-connect": (rec, out) => {
    const t = up(rec.fields.work_type);
    [out.improvement_type, out.improvement_action] = rec.fields.scope === "demolition" ? ["Demolition", "Remove"] : firstType(t, MGO_RULES);
    if (!out.improvement_action && out.improvement_type) out.improvement_action = actionOf(t);
    out.improvement_status = MGO_STATUS[up(rec.fields.status)] ?? null;
    out.application_received_date = isoDate(rec.fields.created);
    out.permit_required = true;
  },
  "leon-valley-report": (rec, out) => {
    const t = up(rec.fields.app_type).replace(/^\/\d{4} \d{1,2}:\d{2}:\d{2} [AP]M /, "");
    [out.improvement_type, out.improvement_action] = firstType(t, LV_RULES);
    if (!out.improvement_action) out.improvement_action = actionOf(t);
    const s = up(rec.fields.status);
    out.improvement_status = /CLOSED|COMPLETE/.test(s) ? "Completed" : /ISSUED/.test(s) ? "Permitted" : null;
    out.application_received_date = mdyToIso(rec.fields.created);
    out.permit_issue_date = mdyToIso(rec.fields.issued);
    out.permit_required = true;
  },
  // Bexar County Public Works storm water quality permit for one lot or home site
  "bexar-swq-permit": (rec, out) => {
    out.improvement_type = "SiteDevelopment";
    out.improvement_status = { "PERMIT ISSUED": "Permitted", COMPLETED: "Completed" }[up(rec.fields.status)] ?? null;
    out.permit_issue_date = isoDate(rec.fields.issued);
    out.permit_required = true;
  },
  // already mapped by the staging thread (validated against the pinned class); carried as is, no contractor
  "prestaged-pi": (rec, out) => {
    for (const [k, v] of Object.entries(rec.fields.pi)) out[k] = v;
    out.contractor_type = null;
  },
  // secondary state source: a licensed installer's installation report (Form T) filed with TDHCA
  "tdhca-mh-installation": (rec, out) => {
    out.improvement_type = "MobileHomeRV";
    out.completion_date = mdyToIso(rec.fields.INSTALL_DATE);
    if (out.completion_date) out.improvement_status = "Completed";
  },
  // secondary state source: a licensed driller's well report filed with TWDB
  "twdb-well-report": (rec, out) => {
    out.improvement_type = "WellPermit";
    out.improvement_action = TWDB_WORK[up(rec.fields.TypeOfWork)] ?? null;
    out.completion_date = isoDate(rec.fields.DrillingEndDate);
    if (out.completion_date) out.improvement_status = "Completed";
  },
  "cosa-demolition": (rec, out) => {
    out.improvement_type = "Demolition";
    out.improvement_action = "Remove";
    out.application_received_date = rec.fields.applied ?? null;
    out.permit_issue_date = rec.fields.issued ?? null;
    out.permit_required = true;
  },
  "cosa-row": (rec, out) => {
    out.improvement_type = ROW_TYPE[rec.fields.work] ?? "RightOfWayPermit";
    out.improvement_status = ROW_STATUS[up(rec.fields.STATUS)] ?? null;
    out.application_received_date = epochUtcDate(rec.fields.CREATE_DATE);
    out.permit_required = true;
  },
  "olmos-park-mgo-fees": (rec, out) => {
    [out.improvement_type, out.improvement_action] = singleTrade(rec.fields.fee_names);
    out.permit_issue_date = rec.fields.issued ?? null;
    out.permit_required = true;
  },
  "balcones-heights-packet": (rec, out) => {
    const c = up(rec.fields.category);
    if (!/OCCUPANCY|SIGN|CONTAINER|^GENERAL$/.test(c)) [out.improvement_type, out.improvement_action] = firstType(c, TRADE_RULES);
    // inspection-log entries print no permit type: one trade only when every inspection that states one agrees
    if (!c && rec.fields.inspections) [out.improvement_type, out.improvement_action] = singleTrade(rec.fields.inspections);
    if (!out.improvement_action) out.improvement_action = actionOf(up(rec.fields.work_type));
    out.application_received_date = mdyToIso(rec.fields.submitted);
    out.permit_issue_date = mdyToIso(rec.fields.issued);
    out.permit_required = true;
  },
  // Fire Marshal occupancy notes that show a building permit (or the certificate of occupancy closing one)
  "bexar-fire-marshal": (rec, out) => {
    if (rec.fields.kinds.some((k) => k === "building_permit" || k === "certificate_of_occupancy")) out.improvement_type = "GeneralBuilding";
    out.permit_required = true;
  },
  "china-grove-report": (rec, out) => {
    const d = up(rec.fields.description);
    if (!/^COO$|SIGN|^AST\b|HIGH PILE|FLAT WORK/.test(d)) [out.improvement_type, out.improvement_action] = firstType(d, TRADE_RULES);
    if (/FINISHOUT/.test(d)) [out.improvement_type, out.improvement_action] = ["CommercialConstruction", "Alteration"];
    if (!out.improvement_action) out.improvement_action = actionOf(d);
    out.permit_required = true;
  },
  // Lytle CivicGov 4.0 "Permit Type" ("Residential - Addition"); no issue date is printed, the filed date is the application.
  // "Closed" shows only that the permit was issued (as Converse Closed): no status.
  "lytle-civicgov": (rec, out) => {
    const t = up(rec.fields.permit_type);
    [out.improvement_type, out.improvement_action] = firstType(t, LYTLE_TYPE);
    out.improvement_status = up(rec.fields.status) === "APPROVED" ? "Permitted" : null;
    out.application_received_date = isoDate(rec.fields.filed);
    out.permit_required = true;
  },
  "universal-city-smartgov": (rec, out) => {
    [out.improvement_type, out.improvement_action] = firstType(up(rec.fields.app_type), UC_TYPE);
    out.improvement_status = UC_STATUS[up(rec.fields.status)] ?? null;
    out.permit_issue_date = mdyToIso(rec.fields.issued);
    out.permit_required = true;
  },
};

export function mapPermit(rec) {
  // a record already published on another property, linked unchanged to this one (lib/sources.py unit_relinks)
  if (rec.source === "published-copy") return { ...rec.fields.record };
  const fn = MAPPERS[rec.source];
  if (!fn) throw new Error(`unknown staged source ${rec.source}`);
  const out = base(rec);
  fn(rec, out);
  for (const k of ["permit_number", "application_received_date", "permit_issue_date", "improvement_action"])
    if (out[k] === null || out[k] === undefined) delete out[k];
  return out;
}

export async function handler({ readCapture, writeJson, writeRelationship }) {
  const permits = JSON.parse(await readCapture("permits"));
  const property = JSON.parse(await readCapture("property"));
  if (permits.length === 0) throw new Error("no permits in capture");
  await writeJson("property", property);
  for (let i = 0; i < permits.length; i++) {
    const name = `property_improvement_${i + 1}`;
    await writeJson(name, mapPermit(permits[i]));
    await writeRelationship({
      type: "property_has_property_improvement",
      name: `relationship_property_property_improvement_${i + 1}`,
      from: "property",
      to: name,
    });
  }
}
