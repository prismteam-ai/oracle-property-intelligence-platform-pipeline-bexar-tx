"""MGO Connect permits for one city (generalized from the Live Oak run). Env: MGO_CITY_DIR (raw/<dir>), MGO_PREFIX
(e.g. LO, AH), MGO_ZIPS (comma list; default: zips with >=50 rows), MGO_CITY_NAME (situs city for no-zip situs rows).
Originally: Live Oak MGO Connect permits (Utku's laptop, team-kit #465) -> BCAD links (held candidate).
Rules: parcelNumber is a County property id AND the permit's number+street equals that parcel's situs
number+street (city stripped, USPS-normalized) -> 'mgo-parcel+address'; otherwise the number+street matches
exactly one County situs among Live Oak ZIPs (or a situs with no zip that names LIVE OAK) -> 'mgo-address-unique'.
usage: mgo_liveoak_link.py <extract-dir> <out-dir>
"""
import collections, glob, json, os, random, re, sys
import pyarrow.parquet as pq
import importlib.machinery, importlib.util

H = os.path.expanduser("~")
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/vendor/oracle-bexar/common")
import addr_norm  # noqa: E402
import suffix_omitted  # noqa: E402
spec = importlib.util.spec_from_loader("bsab", importlib.machinery.SourceFileLoader("bsab", f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build"))
BSA = importlib.util.module_from_spec(spec); spec.loader.exec_module(BSA)

X, OUT = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True)
A = os.environ.get("MGO_COUNTY_DIR", f"{H}/bexar-data/atlas/county6"); PI = os.environ.get("MGO_PI", f"{H}/bexar-data/atlas/pi214")  # part 7: pi236
OUT_TYPES = {"Food Establishment", "Fire Permit", "Sign Permit", "Temp. Signage", "Special Event", "Certificate of Occupancy New Tenant",
             "Certificate of Occupancy Change Owner", "Zone Changes ", "Plats", "Storage Pod", "Temp. Storage", "Site Plan and Preparation", ""}
OUT_TYPES |= {"Tree Pruning/Removal (R)", "Tree Pruning/Removal (C)", "Special Events", "Certificate of Occupancy", "Final Review (ARB)",
              "Preliminary Review (ARB)", "Variance", "Utility Permit", "Banner Sign", "Electric Sign", "Flat Sign", "Monument Sign", "Special (Sign)",
              "Plat/Replat", "Alcohol Beverage", "Garage Sale", "Dumpster/Pod (R)", "Estate Sale", "Zoning Change", "Specific Use Permit", "Other",
              "ROW Purchase ", "Street/Lane/Sidewalk Closure (C)", "Oak Tree Trim / Cutting",
              "Semi-Annual Fire Inspections-C", "Oak Tree Trimming-R", "Oak Tree Trimming-C", "Other/Misc- C", "Other/Misc -R", "Garage Sale-R",
              "Utility Permit-R", "Utility Permit-C", "Sign - Admin Approval-C", "Sign - Admin Approval-R", "Signs - Electrical (Admin Approval)-C",
              "Signs - Electrical (Admin Approval)-R", "Dumpster-R", "Dumpster-C", "Alarm-C", "Alarm-R", "Certificate of Occupancy-C",
              "Tree Trimming (C)", "Tree Trimming (R)", "Sign Permit", "Pod Permit - No Fee", "Garage Sale Permit",
              "Fire Prevention/ Safety", "Government/ Municipal Work - No Fee Permit", "Public Works - No Fee"}
# Olmos Park: "Remove" is tree pruning/removal (1,626 of 1,680 descriptions; the ~60 demolitions in it are left out with it),
# code complaints, variances, utility-company right-of-way work, signs, plats, certificates of occupancy
OUT_TYPES |= {"Remove (R)", "Remove (C)", "Tree Permit (R)", "Tree Permit (C)", "Tree Removal Mitigation (R)", "Sign (C)", "Sign (R)",
              "Certificate of Occupancy (C)", "Building Shell Registration-Certificate of Occupancy (R)",
              "Building Shell Registration-Certificate of Occupancy", "Code Compliant (R)", "Code Compliant (C)",
              "ZBOA – Variance Requested (R)", "ZBOA Variance Requested (C)", "Board of Appeals-Variance (R)", "Plat (R)", "Local Retail",
              "Right of Way Encroachment", "ROW Utility Permit  (R)", "ROW Utility Permit (C)",
              "CPS Utility Contractor – Fuel & Gas Services (R)", "CPS Utility Contractor – Fuel & Gas Services (C)",
              "CPS Utility Contractor – Electrical Services (R)", "CPS Utility Contractor – Electrical Services (C)",
              "VERIZON Contractor – Communication Services (C)", "AT&T Contractor – Communication Services (R)",
              "AT&T Contractor – Communication Services (C)"}
# Hill Country Village: tree work, certificates of occupancy, utility right-of-way work, signs, variances, Misc (food licences,
# dumpster enclosures, driveways mixed); its "Demo" type mixes interior demolition with structure demolitions (see DEMO_TYPES)
OUT_TYPES |= {"Tree", "C of O", "Right Of Way", "Sign", "Variance Request", "Misc"}
# Leon Valley: certificates/registrations/licences, food, signs, sales, fees, tree work, reviews, utility-company work, no type
OUT_TYPES |= {"Animal Tag", "BYOB Permit (COM)", "Bulk Water Permit (Commercial)", "Bulk Water Permit (Residential)", "Cat Colony (Residential)",
              "Certificate of Compliance (Commercial)", "Certificate of Occupancy (Commercial)", "Certificate of Occupancy (Residential)",
              "Certificate of Occupancy - Temporary (Commercial) ", "Temp Certificate of Occupancy (Commercial)", "Fireworks Display ",
              "Flood Plain Development (Commercial)", "Flood Plain Development (Residential)", "Food Permit (Commercial)", "Food Permit (Temporary)",
              "Garage Sales", "Impact Fee (Commercial)", "Impact Fee (Residential)", "Liquor License Permit (Commercial)", "Make Ready (Commercial)",
              "Peddler's Permit (Commercial)", "Portable Storage Unit (RES)", "Rental Registration (Residential)", "Short Term Rentals (RES)",
              "Sign - Permanent (Commercial)", "Sign - Temporary (Commercial)", "Site Plan Review (R)", "Tree Preservation Permit (Residential)",
              "Tree Removal (Commercial)", "Tree Removal (Residential)", "Utility Construction Permit (Commercial)",
              "Utility Construction Permit (Residential)", "Vacant Building Registration",
              "Landscaping Permit (No Increase in Impervious Coverage) (Commercial)"}
# Cibolo: certificates, signs, vendors/events/health, temporary uses and sales trailers, model-home sales-office conversions,
# utility-company right-of-way work, city water/sewer taps and capacity reviews, moving permits, flood plain, no type
OUT_TYPES |= {"Temp. Use", "Mobile Food Vendor", "Cibolo Event", "Health Permit", "Right of Way Commercial", "Temp Use - Sales Trailer",
              "Model Home Conversion", "Temporary Vendor", "Water/Fire Flow", "Water Tap", "Sign - Temporary Banner",
              "Water or Sewer Tap/Water Meter", "Annual Food Vendor (pop up)", "Health (Certificate of Occupancy)",
              "Moving Permit (Moving - any Building or Structure)", "Food Vendor Pop Up Season Pass", "Sign (Monument)",
              "Water & Wastewater Capacity Analysis", "Flood Plain", "Utility Evaluation", "Health - Citizen Complaint", "Master Sign Plan",
              "Fire Miscellaneous"}
# Helotes: food/beverage and vendors, temporary and permanent signs, events, tree work, plan review, utility right-of-way
# excavation, flood plain development (as Leon Valley/Cibolo), certificates of occupancy, no type
OUT_TYPES |= {"Temporary Food/Beverage", "Food Establishment (C)", "Food Truck/Mobile Vendor", "Sign-Temporary (C)", "Special Event (C)",
              "Tree Removal (R)", "Tree Removal (C)", "BB Plan Review", "Right of Way Excavation (C)", "Right of Way Excavation (R)",
              "Flood Plain Dev (R)", "Flood Plain Dev (C)", "Certificate of Occupancy (C)"}
ISSUED = {"Project Closed/Complete", "Permit Issued", "Stop Work Order", "Permit Issued/Closed"}  # Cibolo "Permit Issued/Closed"
# MGO_ISSUED_STATUSES: a city's own issued statuses (Helotes "Issued", "Closed (Completed)"; Oracle 2026-12-01)
ISSUED |= {x for x in os.environ.get("MGO_ISSUED_STATUSES", "").split(",") if x}
EXPIRED = {"Expired", "Expired - Did Not Renew", "Permit Expired - 1"}
# statuses that do not by themselves show issuance (e.g. Terrell Hills "Closed"): held aside like Expired
EXPIRED |= {x for x in os.environ.get("MGO_HOLD_STATUSES", "").split(",") if x}

def street(s):
    """Upper-cased street key with city and unit removed, suffix words as printed."""
    s = BSA.CITY_RE.sub("", " ".join(s.upper().replace(",", " ").split())).strip(" ,")
    return BSA.strip_trailing_unit(BSA.UNIT_RE.sub("", s).strip(" ,"))

def ns(s):
    return addr_norm.norm(street(s))

def core(s):
    """number + street words without suffix or directionals (INTERSTATE = IH); used only to confirm a parcel id."""
    t = ["IH" if x in ("INTERSTATE", "I") else x for x in ns(s).split()]
    t = [x for x in t if x not in addr_norm.DIR_ABBR]
    if len(t) >= 3 and t[-1] in set(addr_norm.SUFFIXES.values()): t = t[:-1]
    return " ".join(t)

rows = {}
CITY_DIR = os.environ.get("MGO_CITY_DIR", "live-oak"); PREFIX = os.environ.get("MGO_PREFIX", "LO")
CITY_NAME = os.environ.get("MGO_CITY_NAME", "LIVE OAK")
for f in glob.glob(f"{X}/raw/{CITY_DIR}/*.json"):
    for r in json.load(open(f))["data"]:
        rows[r["projectID"]] = (r, os.path.basename(f))
situs, by_ns = {}, collections.defaultdict(set)
for line in open(f"{A}/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t")
    situs[pid] = (k, z); by_ns[ns(k)].add((pid, z, CITY_NAME in k.upper()))
cty = set(situs)
grp = set(pq.read_table(f"{PI}/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
pi = pq.read_table(f"{PI}/property_improvement.parquet", columns=["permit_number", "request_identifier"])
pub = {str(x).strip() for c in ("permit_number", "request_identifier") for x in pi.column(c).to_pylist() if x}
# MGO_SAME_PERMIT_HOST: the city's own earlier source (Olmos Park council packets, olmosparktx.api.civicclerk.com) printed the
# same MGO numbers, so a bare number published from that host is this permit
# MGO_JURISDICTION_ID: #236 publishes MGO permits under the bare number with the MGO search request (filters.JURISDICTIONID)
# as source_http_request, so a number published from this city's own MGO jurisdiction is this permit
JUR = os.environ.get("MGO_JURISDICTION_ID"); jur_pub = set()
if JUR:
    t4 = pq.read_table(f"{PI}/property_improvement.parquet", columns=["permit_number", "source_http_request"]).to_pydict()
    for n_, s_ in zip(*t4.values()):
        if n_ and s_ and "JURISDICTIONID" in str(s_):
            q = s_ if isinstance(s_, dict) else json.loads(s_)
            if str(((q.get("json") or {}).get("filters") or {}).get("JURISDICTIONID")) == JUR: jur_pub.add(str(n_).strip())
SAME_HOSTS = [h for h in os.environ.get("MGO_SAME_PERMIT_HOST", "").split(",") if h]  # comma list
SAME_HOST = bool(SAME_HOSTS)
def same_host(s): return bool(s) and any(h in str(s) for h in SAME_HOSTS)
same_host_pub = set(); same_host_parcels = {}
if SAME_HOST:
    t2 = pq.read_table(f"{PI}/property_improvement.parquet", columns=["permit_number", "source_http_request"]).to_pydict()
    same_host_pub = {str(n).strip() for n, s in zip(t2["permit_number"], t2["source_http_request"]) if same_host(s)}
    t3 = pq.read_table(f"{PI}/property_improvement.parquet", columns=["permit_number", "property_cid", "source_http_request"]).to_pydict()
    pc = pq.read_table(f"{PI}/parcel.parquet", columns=["property_cid", "parcel_identifier"]).to_pydict()
    c2p = dict(zip(pc["property_cid"], map(str, pc["parcel_identifier"])))
    same_host_parcels = collections.defaultdict(set)  # holdout: the parcel #202/#214 publishes each such number on
    for n_, c_, s_ in zip(*t3.values()):
        if same_host(s_): same_host_parcels[str(n_).strip()].add(c2p.get(c_))
# MGO_SUFFIX_RULE=1: rows every rule above leaves unmatched may link by situs_suffix_omitted_unique (Oracle ruling 2026-11-30,
# proven per source: holdout on same-host published numbers where there are any, else hand checks)
SO = suffix_omitted.SuffixOmittedIndex(f"{A}/situs.tsv") if os.environ.get("MGO_SUFFIX_RULE") == "1" else None
# MGO_DEMOLITION_REVIEW=<tsv>: Olmos Park "Remove" rows (otherwise tree work, out of scope) kept as demolitions when the
# description names a demolition and a structure, has no tree word, the status is issued, and the hand review says keep
DEMO_REVIEW = {}
if os.environ.get("MGO_DEMOLITION_REVIEW"):
    for line in open(os.environ["MGO_DEMOLITION_REVIEW"]).read().splitlines()[1:]:
        n_, d_, why_ = line.split("\t"); DEMO_REVIEW[n_] = (d_, why_)
DEMO_TYPES = set(os.environ.get("MGO_DEMOLITION_TYPES", "Remove (R),Remove (C)").split(","))
DEMO_A = re.compile(r"\bDEMO|DEMOLISH|DEMOLITION|TEAR(ING)? DOWN|\bRAZE|\bWRECK")
DEMO_B = re.compile(r"\b(HOUSE|HOME|RESIDENCE|DWELLING|GARAGE|CARPORT|SHED|BARN|BUILDING|STRUCTURE|GUEST ?HOUSE|POOL|SLAB|FOUNDATION"
                    r"|PORCH|PATIO COVER|ADDITION|WALL)S?\b")
DEMO_C = re.compile(r"TREE|OAK|PRUN|TRIM|LIMB|STUMP|BRUSH|HEDGE")
zips = collections.Counter(r["projectZip"][:5] for r, _ in rows.values())
LO_ZIPS = set(os.environ["MGO_ZIPS"].split(",")) if os.environ.get("MGO_ZIPS") else {z for z, n in zips.items() if n >= 50 and re.fullmatch(r"782\d\d|781\d\d", z)}

def link_row(r):
    """-> (pid, rule, None) or (None, None, reason)."""
    key = ns(r["projectAddress"] or ""); z = (r["projectZip"] or "")[:5]
    if not re.match(r"\d+[A-Z]?\s+\S", key): return None, None, "unlinked:no_number"
    pn = re.sub(r"\D", "", r["parcelNumber"] or "")
    if pn and pn in cty:
        if ns(situs[pn][0]) == key: return pn, "mgo-parcel+address", None
        if core(situs[pn][0]) == core(key) and core(key).split()[0] == key.split()[0]: return pn, "mgo-parcel+number+street-core", None
        return None, None, "drop:parcel_address_disagree"  # conflicting evidence: never fall back to the address
    c = {p for p, sz, lo in by_ns.get(key, ()) if sz in LO_ZIPS or (not sz and lo) or (sz and sz == z)}
    if len(c) == 1: return next(iter(c)), "mgo-address-unique", None
    if c: return None, None, "unlinked:ambiguous"
    if SO:
        p, why = SO.link_zips(street(r["projectAddress"] or ""), [z] if z else sorted(LO_ZIPS))
        if p: return p, suffix_omitted.RULE, None
    return None, None, "unlinked:unmatched"

st = collections.Counter(); links = []; unl = []
for r, f in rows.values():
    if SO and (r["projectNumber"] or "").strip() in same_host_parcels:  # holdout, before any scope or status filter
        p, rule_, _ = link_row(r)
        if rule_ == suffix_omitted.RULE: st["holdout_suffix:" + ("same" if p in same_host_parcels[r["projectNumber"].strip()] else "different")] += 1
    st["rows"] += 1
    n = (r["projectNumber"] or "").strip(); wt = r["workType"] or ""; s = (r["projectStatus"] or "").strip()  # Olmos Park "Permit Issued "
    if n.upper() == "TEST" or "TEST" in (r["projectAddress"] or "").upper(): st["drop:test"] += 1; continue
    scope = None
    if wt in DEMO_TYPES and DEMO_REVIEW:
        d = " ".join(((r["projectDescription"] or "") + " " + (r["projectName"] or "")).upper().split())
        if DEMO_A.search(d) and DEMO_B.search(d) and not DEMO_C.search(d) and s in ISSUED:
            assert n in DEMO_REVIEW, f"demolition candidate {n} not hand-reviewed"
            if DEMO_REVIEW[n][0] == "keep": scope = "demolition"
            else: st["drop:demolition_review"] += 1; continue
    if wt in DEMO_TYPES and DEMO_REVIEW and not scope: st["drop:not_a_structure_demolition"] += 1; continue
    if wt in OUT_TYPES and not scope: st["drop:out_of_scope_type"] += 1; continue
    st["improvement_rows"] += 1
    if s in EXPIRED: st["status:expired"] += 1; status_class = "expired"
    elif s in ISSUED: status_class = "issued"
    else: st["drop:not_issued"] += 1; continue
    # #214 has no Live Oak permits; bare YYYY-N numbers collide with Leon Valley/Converse, so dedupe only on our namespace
    if f"MGO-{PREFIX}-{n}" in pub: st["number_published"] += 1; continue
    if n in jur_pub: st["number_published_same_mgo_jurisdiction"] += 1; continue
    if n in same_host_pub: st["number_published_from_city_source"] += 1; continue
    z = (r["projectZip"] or "")[:5]
    pid, rule, why = link_row(r)
    if pid is None:
        st[why] += 1
        if why == "unlinked:unmatched": unl.append({"permit_number": n, "address": r["projectAddress"], "zip": z, "work_type": wt, "status": s,
                                                    "status_class": status_class, "date_created": r["dateCreated"][:10], "raw_file": f})
        continue
    st[f"linked:{rule}:{status_class}"] += 1
    links.append({"permit_number": n, "bcad_prop_id": pid, "rule": rule, "work_type": wt, "status": s, "status_class": status_class,
                  "date_created": r["dateCreated"][:10], "address": r["projectAddress"], "zip": z, "parcel_number": r["parcelNumber"],
                  "situs": situs[pid][0], "raw_file": f, "first_permit": pid not in grp,
                  **({"scope": "demolition", "description": " ".join((r["projectDescription"] or "").split())} if scope else {})})
def fps(cls): return {x["bcad_prop_id"] for x in links if x["first_permit"] and x["status_class"] in cls}
fp_i, fp_all = fps({"issued"}), fps({"issued", "expired"})
sm = {"live_oak_zips": sorted(LO_ZIPS), "counts": dict(sorted(st.items())), "permits_issued": sum(x["status_class"] == "issued" for x in links),
      "permits_with_expired": len(links), "properties": len({x["bcad_prop_id"] for x in links}),
      "first_permit_issued_only": len(fp_i), "first_permit_with_expired": len(fp_all)}
json.dump(sm, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(sm, indent=1))
with open(f"{OUT}/unlinked_unmatched.jsonl", "w") as fh:
    for x in unl: fh.write(json.dumps(x) + "\n")
with open(f"{OUT}/links.jsonl", "w") as fh:
    for x in links: fh.write(json.dumps(x) + "\n")
open(f"{OUT}/first_permit_issued.txt", "w").write("\n".join(sorted(fp_i, key=int)) + "\n")
open(f"{OUT}/first_permit_with_expired.txt", "w").write("\n".join(sorted(fp_all, key=int)) + "\n")
for rule in ("mgo-parcel+address", "mgo-parcel+number+street-core", "mgo-address-unique", suffix_omitted.RULE):
    xs = [x for x in links if x["rule"] == rule and x["first_permit"]]
    for x in random.Random(418).sample(xs, min(20, len(xs))):
        print(rule, "|", x["permit_number"], x["work_type"][:22], x["status_class"], "|", x["address"], x["zip"], "| parcel", x["parcel_number"], "->", x["bcad_prop_id"], x["situs"])
