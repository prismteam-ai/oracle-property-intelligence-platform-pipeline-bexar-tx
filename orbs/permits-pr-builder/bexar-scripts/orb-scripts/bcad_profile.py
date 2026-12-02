"""Profile BCAD-missing (gap) and county7-absent PropIDs: legal wording classes, BxCoMAT address presence, samples."""
import collections, glob, json, os, re, random, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); D = f"{H}/bexar-in/next/bcad-parcels"
gap = set(open(f"{D}/missing_gap.txt").read().split()) | set(open(f"{D}/missing_new.txt").read().split())
ret = set(open(f"{D}/county7_absent_from_layer.txt").read().split())  # no own polygon, NOT retired
bl = {}
for f in glob.glob(f"{D}/pages/*.json"):
    for x in json.load(open(f))["features"]:
        a = x["attributes"]
        if a.get("PropID"): bl[str(int(a["PropID"]))] = str(a.get("LglDesc") or "").upper()
cp = pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text", "property_type", "property_usage_type"]).to_pydict()
cl = {str(p): (str(l or "").upper(), t, u) for p, l, t, u in zip(*cp.values())}
bx = set()
for f in glob.glob(f"{H}/bexar-in/next/bxcomat/raw/pages/*.json"):
    for x in json.load(open(f))["features"]:
        p = (x["attributes"].get("PropID") or "").split(".")[0]
        if p.isdigit(): bx.add(p)
K = [("condo/unit", r"CONDO|\bUNIT\b|\bAPT\b|TOWNHO"), ("mobile home/improvement only", r"\bMH\b|MOBILE|\bIMP(ROVEMENT)? ONLY\b|\bIMPS?\b"), ("udi/undivided", r"UNDIV|\bUDI\b|\d+(\.\d+)?\s*%|INT(EREST)?\b"),
     ("new/created/na", r"\bNEW\b|CREATED|\bN/?A\b"), ("acreage/abstract tract", r"\bABS\b|\bP-\d"), ("subdivision lot", r"\bLOT\b")]
def prof(ids, L):
    c = collections.Counter()
    for p in ids: c[next((k for k, rx in K if re.search(rx, L.get(p, ""))), "other")] += 1
    return dict(c)
r = random.Random(1)
out = {"missing_from_county7": {"n": len(gap), "with_bxcomat_address_point": len(gap & bx), "legal_classes": prof(gap, bl),
                                "propid_bands": dict(collections.Counter(f"{int(p)//100000*100000}+" for p in gap).most_common(16))},
       "county7_absent_from_layer": {"n": len(ret), "with_bxcomat_address_point": len(ret & bx), "legal_classes": prof(ret, {p: v[0] for p, v in cl.items()}),
                                     "property_type": dict(collections.Counter(cl[p][1] for p in ret).most_common(8)),
                                     "usage": dict(collections.Counter(cl[p][2] for p in ret).most_common(8))}}
print(json.dumps(out, indent=1))
print("--- 12 missing samples"); [print(p, "|", bl[p][:120], "| bx" if p in bx else "") for p in r.sample(sorted(gap), 12)]
print("--- 12 county7-absent samples"); [print(p, "|", cl[p][0][:120], "|", cl[p][1], cl[p][2], "| bx" if p in bx else "") for p in r.sample(sorted(ret), 12)]
json.dump(out, open(f"{D}/profile.json", "w"), indent=1)
