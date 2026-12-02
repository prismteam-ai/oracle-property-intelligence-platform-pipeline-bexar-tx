"""Live Oak MGO Connect permits (Utku's laptop, team-kit #465) -> BCAD links (held candidate).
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
spec = importlib.util.spec_from_loader("bsab", importlib.machinery.SourceFileLoader("bsab", f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build"))
BSA = importlib.util.module_from_spec(spec); spec.loader.exec_module(BSA)

X, OUT = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True)
A = f"{H}/bexar-data/atlas/county6"; PI = f"{H}/bexar-data/atlas/pi214"
OUT_TYPES = {"Food Establishment", "Fire Permit", "Sign Permit", "Temp. Signage", "Special Event", "Certificate of Occupancy New Tenant",
             "Certificate of Occupancy Change Owner", "Zone Changes ", "Plats", "Storage Pod", "Temp. Storage", "Site Plan and Preparation", ""}
ISSUED = {"Project Closed/Complete", "Permit Issued", "Stop Work Order"}
EXPIRED = {"Expired", "Expired - Did Not Renew", "Permit Expired - 1"}

def ns(s):
    s = BSA.CITY_RE.sub("", " ".join(s.upper().replace(",", " ").split())).strip(" ,")
    s = BSA.strip_trailing_unit(BSA.UNIT_RE.sub("", s).strip(" ,"))
    return addr_norm.norm(s)

def core(s):
    """number + street words without suffix or directionals (INTERSTATE = IH); used only to confirm a parcel id."""
    t = ["IH" if x in ("INTERSTATE", "I") else x for x in ns(s).split()]
    t = [x for x in t if x not in addr_norm.DIR_ABBR]
    if len(t) >= 3 and t[-1] in set(addr_norm.SUFFIXES.values()): t = t[:-1]
    return " ".join(t)

rows = {}
for f in glob.glob(f"{X}/raw/live-oak/*.json"):
    for r in json.load(open(f))["data"]:
        rows[r["projectID"]] = (r, os.path.basename(f))
situs, by_ns = {}, collections.defaultdict(set)
for line in open(f"{A}/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t")
    situs[pid] = (k, z); by_ns[ns(k)].add((pid, z, "LIVE OAK" in k.upper()))
cty = set(situs)
grp = set(pq.read_table(f"{PI}/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
pi = pq.read_table(f"{PI}/property_improvement.parquet", columns=["permit_number", "request_identifier"])
pub = {str(x).strip() for c in ("permit_number", "request_identifier") for x in pi.column(c).to_pylist() if x}
zips = collections.Counter(r["projectZip"][:5] for r, _ in rows.values())
LO_ZIPS = {z for z, n in zips.items() if n >= 50 and re.fullmatch(r"782\d\d|781\d\d", z)}

st = collections.Counter(); links = []
for r, f in rows.values():
    st["rows"] += 1
    n = (r["projectNumber"] or "").strip(); wt = r["workType"] or ""; s = r["projectStatus"]
    if n.upper() == "TEST" or "TEST" in (r["projectAddress"] or "").upper(): st["drop:test"] += 1; continue
    if wt in OUT_TYPES: st["drop:out_of_scope_type"] += 1; continue
    st["improvement_rows"] += 1
    if s in EXPIRED: st["status:expired"] += 1; status_class = "expired"
    elif s in ISSUED: status_class = "issued"
    else: st["drop:not_issued"] += 1; continue
    # #214 has no Live Oak permits; bare YYYY-N numbers collide with Leon Valley/Converse, so dedupe only on our namespace
    if f"MGO-LO-{n}" in pub: st["number_published"] += 1; continue
    key = ns(r["projectAddress"] or ""); z = (r["projectZip"] or "")[:5]
    if not re.match(r"\d+[A-Z]?\s+\S", key): st["unlinked:no_number"] += 1; continue
    pn = re.sub(r"\D", "", r["parcelNumber"] or "")
    pid = rule = None
    if pn and pn in cty:
        if ns(situs[pn][0]) == key: pid, rule = pn, "mgo-parcel+address"
        elif core(situs[pn][0]) == core(key) and core(key).split()[0] == key.split()[0]: pid, rule = pn, "mgo-parcel+number+street-core"
        else:
            st["drop:parcel_address_disagree"] += 1; continue  # conflicting evidence: never fall back to the address
    if pid is None:
        c = {p for p, sz, lo in by_ns.get(key, ()) if sz in LO_ZIPS or (not sz and lo) or (sz and sz == z)}
        if len(c) == 1: pid, rule = next(iter(c)), "mgo-address-unique"
        elif c: st["unlinked:ambiguous"] += 1; continue
        else: st["unlinked:unmatched"] += 1; continue
    st[f"linked:{rule}:{status_class}"] += 1
    links.append({"permit_number": n, "bcad_prop_id": pid, "rule": rule, "work_type": wt, "status": s, "status_class": status_class,
                  "date_created": r["dateCreated"][:10], "address": r["projectAddress"], "zip": z, "parcel_number": r["parcelNumber"],
                  "situs": situs[pid][0], "raw_file": f, "first_permit": pid not in grp})
def fps(cls): return {x["bcad_prop_id"] for x in links if x["first_permit"] and x["status_class"] in cls}
fp_i, fp_all = fps({"issued"}), fps({"issued", "expired"})
sm = {"live_oak_zips": sorted(LO_ZIPS), "counts": dict(sorted(st.items())), "permits_issued": sum(x["status_class"] == "issued" for x in links),
      "permits_with_expired": len(links), "properties": len({x["bcad_prop_id"] for x in links}),
      "first_permit_issued_only": len(fp_i), "first_permit_with_expired": len(fp_all)}
json.dump(sm, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(sm, indent=1))
with open(f"{OUT}/links.jsonl", "w") as fh:
    for x in links: fh.write(json.dumps(x) + "\n")
open(f"{OUT}/first_permit_issued.txt", "w").write("\n".join(sorted(fp_i, key=int)) + "\n")
open(f"{OUT}/first_permit_with_expired.txt", "w").write("\n".join(sorted(fp_all, key=int)) + "\n")
for rule in ("mgo-parcel+address", "mgo-parcel+number+street-core", "mgo-address-unique"):
    xs = [x for x in links if x["rule"] == rule and x["first_permit"]]
    for x in random.Random(418).sample(xs, min(20, len(xs))):
        print(rule, "|", x["permit_number"], x["work_type"][:22], x["status_class"], "|", x["address"], x["zip"], "| parcel", x["parcel_number"], "->", x["bcad_prop_id"], x["situs"])
