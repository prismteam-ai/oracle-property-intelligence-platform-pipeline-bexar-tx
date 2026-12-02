"""Per-row evidence for the 100-row alias sample: format-variant match (suffix/LOOP/HWY spelling), same street+number in another
zip, street present anywhere in the county, nearest county street names, and BCAD numbers on the street.
usage: alias_diag_features.py <alias-diag dir>"""
import collections, difflib, json, os, re, sys
H = os.path.expanduser("~"); D = sys.argv[1]
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm  # noqa: E402
SFX = {"RD", "ST", "DR", "AVE", "BLVD", "LN", "PKWY", "CT", "CIR", "PL", "TRL", "WAY", "HWY", "LOOP", "PASS", "CV", "PATH", "RUN",
       "TRCE", "TRACE", "PLACE", "LANE", "DRIVE", "ROAD", "STREET", "AVENUE", "CREEK", "CRK", "BEND", "BND", "TER", "TERRACE",
       "PARKWAY", "BLF", "BLUFF", "HL", "HILL", "XING", "SQ", "PT", "VW", "VLY", "RDG", "GLN", "FWY", "EXPY", "PARK", "PARQUE"}
AB = {"TRACE": "TRCE", "PLACE": "PL", "LANE": "LN", "CREEK": "CRK", "BEND": "BND", "TERRACE": "TER", "BLUFF": "BLF", "HIGHWAY": "HWY",
      "PARKWAY": "PKWY", "DRIVE": "DR", "ROAD": "RD", "STREET": "ST", "AVENUE": "AVE", "RANCH": "RNCH", "STATE": "ST", "IH-10": "IH 10",
      "I-35": "IH 35", "I-10": "IH 10", "CENTER": "CTR", "MOUNT": "MT", "SAINT": "ST"}
def canon(s):
    t = [AB.get(w, w) for w in re.sub(r"[^A-Z0-9 ]", " ", s.replace("'", "")).split()]
    t = [w for w in t if w not in ("LOOP", "US", "STATE", "FM", "SH", "LP", "N", "S", "E", "W", "NE", "NW", "SE", "SW")]
    while len(t) > 1 and t[-1] in SFX | set(AB.values()): t.pop()
    return " ".join(t)
zs = collections.defaultdict(lambda: collections.defaultdict(set)); st_all = collections.defaultdict(lambda: collections.defaultdict(set))
cz = collections.defaultdict(lambda: collections.defaultdict(set))
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t")
    t = addr_norm.norm(k).split()
    if len(t) < 2 or not t[0][0].isdigit(): continue
    s = " ".join(t[1:]); zs[z][s].add(t[0]); st_all[s][z].add(t[0]); cz[z][canon(s)].add((t[0], s))
names = list(st_all); cnames = collections.defaultdict(set)
for s in names: cnames[canon(s)].add(s)
out = []
for x in map(json.loads, open(f"{D}/sample100.jsonl")):
    n, s, z = x["num"], x["street"], x["zip"]; c = canon(s)
    fmt = sorted({s2 for (nn, s2) in cz[z].get(c, ()) if nn == n})
    oth = sorted(zz for zz, nums in st_all.get(s, {}).items() if n in nums and zz != z)
    oth_c = sorted({(zz, s2) for s2 in cnames.get(c, ()) for zz, nums in st_all[s2].items() if n in nums and zz != z})[:4]
    any_c = sorted(cnames.get(c, ()))[:5]
    near = difflib.get_close_matches(c, list(cnames), n=4, cutoff=0.75)
    nums_c = sorted({nn for (nn, s2) in cz[z].get(c, ())}, key=lambda v: (len(v), v))
    x.update({"canon": c, "fmt_match_in_zip": fmt, "same_street_num_other_zip": oth, "canon_num_other_zip": oth_c,
              "county_streets_same_canon": any_c, "near_canon_names": near, "canon_nums_in_zip_n": len(nums_c),
              "canon_nums_in_zip": nums_c[:10]})
    out.append(x)
with open(f"{D}/sample100-features.jsonl", "w") as f:
    for x in out: f.write(json.dumps(x) + "\n")
for i, x in enumerate(out):
    r = x["raw"]
    print(i, x["permit"], x["key"], x["zip"], "| fmt", x["fmt_match_in_zip"], "| oz", x["same_street_num_other_zip"] or x["canon_num_other_zip"],
          "| cty", x["county_streets_same_canon"][:3], "| near", x["near_canon_names"][:3], "| nz", x["canon_nums_in_zip_n"], x["canon_nums_in_zip"][:6],
          "|", r.get("A/P Type", ""), r.get("Res/Com", ""), r.get("New/Existg", ""), r.get("Loc", "")[:25].replace("\n", " "))
