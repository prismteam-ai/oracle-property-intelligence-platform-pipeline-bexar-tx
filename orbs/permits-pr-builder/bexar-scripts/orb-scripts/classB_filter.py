"""Oracle T-afc2abf4 ruling on SA legacy class B point-in-parcel relinks: keep a row only if
(1) the parcel is multi-unit/complex/commercial, (2) the permit's house number is inside a range the parcel
documents (situs range, or a range/building-number list in the legal description), (3) no other parcel has
that exact number+street as situs. usage: classB_filter.py <classB.jsonl> <out-dir>"""
import collections, json, os, random, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm
A = f"{H}/bexar-data/atlas/county6"; PI = f"{H}/bexar-data/atlas/pi214"; OUT = sys.argv[2]; os.makedirs(OUT, exist_ok=True)
pr = pq.read_table(f"{A}/county_property.parquet", columns=["parcel_identifier", "property_type", "property_usage_type", "property_legal_description_text"]).to_pydict()
prop = {p: (t, u, (l or "").upper()) for p, t, u, l in zip(*pr.values())}
grp = set(pq.read_table(f"{PI}/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
held = set()
for f in (f"{H}/bexar-in/next/units/final/first_permit_property_ids.txt", f"{H}/bexar-in/next/lv2124/out/first_permit_property_ids.txt", "/tmp/bsb_fp.txt"):
    held |= set(open(f).read().split())
CITY = re.compile(r"\s+(SAN ANTONIO|TX)\b.*$")
situs, by_ns = collections.defaultdict(list), collections.defaultdict(set)
for line in open(f"{A}/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t")
    s = addr_norm.norm(CITY.sub("", k)); situs[pid].append(s)
    m = re.match(r"(\d+)\s+(.*)", s)
    if m: by_ns[(m[1], m[2])].add(pid)
RANGE = re.compile(r"\b(\d+)\s*-\s*(\d+)\b")
def street_of(s):
    m = re.match(r"(\d+)[A-Z]?\s+(.*)", s); return (int(m[1]), m[2]) if m else (None, s)
def complex_parcel(p):
    t, u, l = prop[p]
    if t in ("SingleFamily", "VacantLand", "MobileHome", "LandParcel"):
        return bool(re.search(r"COMMON (ELEMENT|AREA)|CONDO|TOWNHOME|APARTMENT|APTS\b", l)) and t != "VacantLand"
    return t in ("Building", "MultipleFamily") or (u not in ("Residential", None))
def range_covered(p, num, street):
    for s in situs[p]:  # situs range: '100-150 MAIN ST'
        m = re.match(r"(\d+)\s*-\s*(\d+)\s+(.*)", s)
        if m and int(m[1]) <= num <= int(m[2]) and addr_norm.norm(m[3]) == street: return "situs_range"
    l = prop[p][2]; nm = street.split()
    core = nm[1] if len(nm) > 1 and nm[0] in addr_norm.DIR_ABBR else nm[0]
    for m in RANGE.finditer(l):  # legal range followed (within 30 chars) by the street name
        a, b = int(m[1]), int(m[2])
        if a < b <= a + 2000 and a <= num <= b and core in l[m.end():m.end() + 30]: return "legal_range"
    if re.search(rf"\b{num}\b", l) and core in l: return "legal_lists_number"  # building/address list naming this number
    return None
st = collections.Counter(); keep = []; reroute = []
for r in map(json.loads, open(sys.argv[1])):
    p = str(r["parcel_identifier"]); leg = addr_norm.norm(r["legacy_street_key_raw"]); num, street = street_of(leg)
    st["rows"] += 1
    if num is None: st["drop:no_number"] += 1; continue
    other = by_ns.get((str(num), street), set()) - {p}
    if other:
        if len(other) == 1: st["reroute:exact_situs_elsewhere"] += 1; reroute.append({**r, "parcel_identifier": next(iter(other))}); continue
        st["drop:exact_situs_ambiguous"] += 1; continue
    if not complex_parcel(p): st["drop:single_family_or_vacant"] += 1; continue
    why = range_covered(p, num, street)
    if not why: st["drop:number_not_documented"] += 1; continue
    st[f"keep:{why}"] += 1
    keep.append({**r, "link_class": "B", "link_rule": f"point_in_parcel+range_covered:{why}", "first_permit_property": p not in grp})
props = {r["parcel_identifier"] for r in keep}; fp = {p for p in props if p not in grp}
rr_fp = {r["parcel_identifier"] for r in reroute if r["parcel_identifier"] not in grp}
sm = {"counts": dict(st), "kept_rows": len(keep), "kept_properties": len(props), "kept_first_permit": len(fp),
      "kept_first_permit_net_of_held": len(fp - held), "reroute_properties": len({r['parcel_identifier'] for r in reroute}), "reroute_first_permit": len(rr_fp)}
json.dump(sm, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(sm, indent=1))
with open(f"{OUT}/classB_kept.jsonl", "w") as f:
    for r in keep: f.write(json.dumps(r) + "\n")
with open(f"{OUT}/classB_reroute_candidates.jsonl", "w") as f:
    for r in reroute: f.write(json.dumps(r) + "\n")
