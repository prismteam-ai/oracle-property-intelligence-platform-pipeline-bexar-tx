"""Filter-1 narrowing (Oracle 2026-12-01): pattern counts of county7 legal/situs retire words."""
import collections, json, os, random, re
import pyarrow.parquet as pq
H = os.path.expanduser("~")
cp = pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text"]).to_pydict()
legal = {str(p): str(l or "").upper() for p, l in zip(*cp.values())}
situs = {}
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    a, z, p, _ = line.rstrip("\n").split("\t"); situs[p] = a.upper()
W = {"MERGE": r"\bMERGE", "DELETED": r"\bDELETED\b", "INACTIVE": r"\bINACTIVE\b", "SPLIT INTO": r"\bSPLIT\s+INTO\b", "PER PLAT": r"\bPER\s+PLAT\b",
     "SPLIT(other)": r"\bSPLIT\b(?!\s+INTO)", "RETIRED": r"\bRETIRED\b", "(D)": r"\(D\)"}
c = collections.Counter(); newc = collections.Counter(); ex = collections.defaultdict(list)
def new_before(t, m): return bool(re.search(r"\bNEW\b[^|]{0,40}$", t[:m.start()]))  # NEW earlier in the same clause
bare = []
for p, l in legal.items():
    t = l + " | " + situs.get(p, "")
    for k, rx in W.items():
        ms = list(re.finditer(rx, t))
        if not ms: continue
        c[k] += 1
        if all(new_before(t, m) for m in ms): newc[k] += 1
    if re.search(W["PER PLAT"], t) and not any(re.search(W[k], t) for k in ("MERGE", "DELETED", "INACTIVE", "SPLIT INTO")) \
       and not all(new_before(t, m) for m in re.finditer(W["PER PLAT"], t)):
        bare.append(p)
print("parcels with word:", dict(c)); print("all occurrences preceded by NEW:", dict(newc))
pat = collections.Counter()
for p in bare:
    l = legal[p]; m = re.search(r"(.{0,30})\bPER\s+PLAT\b(.{0,25})", l)
    pat[re.sub(r"\d", "#", (m[1] + "PER PLAT" + m[2]) if m else "situs:" + situs.get(p, ""))[-60:].strip()] += 1
print("bare PER PLAT parcels:", len(bare)); print("distinct patterns:", len(pat))
for k, v in pat.most_common(40): print(v, "|", k)
json.dump({"bare_per_plat": bare, "patterns": pat.most_common()}, open("/tmp/f1_patterns.json", "w"))
r = random.Random(20261201)
print("--- 20 random bare PER PLAT"); [print(p, "|", legal[p][:150], "|", situs.get(p)) for p in r.sample(bare, 20)]
