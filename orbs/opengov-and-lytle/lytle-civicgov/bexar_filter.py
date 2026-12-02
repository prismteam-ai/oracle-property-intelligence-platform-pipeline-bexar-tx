"""Keep building permits and flag rows that fall on a Bexar parcel.

Bexar candidates = permit address (number + street core) matches a Bexar parcel situs in
bexar_parcels_78052.json (maps.bexar.org Parcels layer, Situs LIKE '%78052%'), or the Lytle
"Parcel #" equals a Bexar PropID whose situs has the same house number and street core.
Writes data/permits_building.csv (all counties, with bexar_* columns) and prints counts.

Usage: python3 -I bexar_filter.py <dir containing data/ and bexar_parcels_78052.json>
"""
import collections, csv, json, os, re, sys

D = sys.argv[1]
SUFFIX = {"RD", "ROAD", "DR", "DRIVE", "ST", "STREET", "LN", "LANE", "AVE", "AVENUE", "CT", "COURT", "TRL",
          "TRAIL", "WAY", "BLVD", "PKWY", "CIR", "CIRCLE", "LOOP", "PL", "PLACE", "HWY", "PASS", "RUN", "PATH",
          "COVE", "CV", "XING", "BND", "BEND", "HTS", "PT"}
DIRS = {"N", "S", "E", "W", "NORTH", "SOUTH", "EAST", "WEST"}


def key(addr):
    a = re.sub(r"[^A-Z0-9 ]", " ", (addr or "").upper().split("\n")[0])
    toks = [t for t in a.split() if t not in SUFFIX and t not in DIRS]
    if not toks or not toks[0].isdigit():
        return None
    return " ".join(toks)


def street(addr):
    k = key(addr) or " ".join(t for t in re.sub(r"[^A-Z0-9 ]", " ", (addr or "").upper().split("\n")[0]).split()
                              if t not in SUFFIX and t not in DIRS)
    return " ".join(t for t in k.split() if not t.isdigit())


bexar = json.load(open(os.path.join(D, "bexar_parcels_78052.json")))
inside = json.load(open(os.path.join(D, "bexar_parcels_in_lytle.json")))["features"]
bexar += [f["attributes"] for f in inside]
by_key = collections.defaultdict(list)
by_id = {}
for p in bexar:
    k = key(p["Situs"])
    if k:
        by_key[k].append(p)
    by_id[str(int(p["PropID"]))] = p

rows = list(csv.DictReader(open(os.path.join(D, "data", "permits_all.csv"))))
types = collections.Counter(r["Permit Type"] for r in rows)
print("all rows", len(rows))
for t, n in types.most_common():
    print(f"  {n:5d}  {t}")

NON_BUILDING = re.compile(r"sign|food|health|garage sale|solicit|peddl|vendor|alcohol|special event|tent|"
                          r"beverage|license|registration|zoning|plat|variance|backflow|burn|tree|"
                          r"right.of.way|right of way", re.I)
out = []
for r in rows:
    bld = not NON_BUILDING.search(r["Permit Type"] or "")
    k = key(r["Location"])
    hit, rule = None, ""
    p = by_id.get(re.sub(r"\D", "", r["Parcel #"] or ""))
    if p and key(p["Situs"]) == k:
        hit, rule = p, "parcel+address"
    elif p and street(p["Situs"]) and street(p["Situs"]) == street(r["Location"]):
        hit, rule = p, "parcel+street"
    elif k and len(by_key.get(k, [])) == 1:
        hit, rule = by_key[k][0], "address-unique"
    r["source_record_id"] = f"LYTLE-CG-{r['civicgov_id']}"
    r["is_building"] = bld
    r["bexar_prop_id"] = str(int(hit["PropID"])) if hit else ""
    r["bexar_situs"] = hit["Situs"].replace("\r\n", ", ") if hit else ""
    r["bexar_rule"] = rule
    out.append(r)

cols = list(out[0].keys())
with open(os.path.join(D, "data", "permits_building.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, cols)
    w.writeheader()
    w.writerows(r for r in out if r["is_building"])
b = [r for r in out if r["is_building"]]
bx = [r for r in b if r["bexar_prop_id"]]
print("building rows", len(b), "non-building", len(out) - len(b))
print("bexar building rows", len(bx), "properties", len({r["bexar_prop_id"] for r in bx}),
      collections.Counter(r["bexar_rule"] for r in bx))
for r in bx:
    print("  ", r["Permit #"] or r["Application #"], r["Status"], r["Permit Type"], "|", r["Location"], r["Zip"],
          "| parcel", r["Parcel #"], "->", r["bexar_prop_id"], r["bexar_situs"])
