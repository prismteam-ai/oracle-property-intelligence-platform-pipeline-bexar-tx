"""COSA AGOL Permits_Issued point-in-parcel for still-unlinked BuildSA rows, class A rule: every AGOL point for the permit falls in
exactly one parcel, all the same, an active County property; the BuildSA printed address and the AGOL address both have the same
house number + street as that parcel's situs (zip may differ; a directional the permit omits is allowed, as class A).
usage: cosa_agol_classA.py <pip.jsonl> <out-dir>"""
import collections, json, os, random, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); P, OUT = sys.argv[1:3]; os.makedirs(OUT, exist_ok=True); N = f"{H}/bexar-in/next"
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm  # noqa: E402
DIRS = set(addr_norm.DIR_ABBR)
def toks(s):
    s = re.sub(r",.*$", "", " ".join(str(s or "").upper().split()))  # AGOL "243 BURKE AVE, City of San Antonio, TX 78225"
    t = addr_norm.norm(s).split()
    return t if len(t) >= 2 and re.fullmatch(r"\d+[A-Z]?", t[0]) else None
def same(a, b):
    if not a or not b or a[0] != b[0]: return False
    if a == b: return True
    return [x for x in a if x not in DIRS] == [x for x in b if x not in DIRS] and len(set(a) - DIRS) == len(set(b) - DIRS) and not (set(a) & DIRS)
situs = collections.defaultdict(list)
for l in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    k, z, p, _ = l.rstrip("\n").split("\t"); situs[p].append(k)
cp = pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text"]).to_pydict()
active = {str(p) for p, l in zip(cp["parcel_identifier"], cp["property_legal_description_text"]) if not re.search(r"MERGE|RETIRE|INACTIVE|DELETED", str(l or "").upper())}
grp = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/pi236/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
c = collections.Counter(); links = []
for r in map(json.loads, open(P)):
    c["rows"] += 1
    hits = [tuple(sorted({q["PropID"] for q in x["parcels"] if q["PropID"]})) for x in r["pip"]]
    if not hits: c["no_point"] += 1; continue
    if any(len(h) != 1 for h in hits): c["point_not_in_exactly_one_parcel"] += 1; continue
    if len(set(hits)) != 1: c["points_disagree"] += 1; continue
    pid = hits[0][0]
    if pid not in active: c["parcel_not_active"] += 1; continue
    sit = [toks(s) for s in situs[pid]] + [toks(q["Situs"].split("\r")[0].split("\n")[0]) for x in r["pip"] for q in x["parcels"]]
    bk = toks(r["buildsa"].get("key")); ak = [toks(a["Address"]) for a in r["agol"]]
    if not bk: c["buildsa_no_numbered_address"] += 1; continue
    if not any(same(bk, s) for s in sit): c["buildsa_address_disagrees_with_parcel"] += 1; continue
    if not all(any(same(a, s) for s in sit) for a in ak): c["agol_address_disagrees_with_parcel"] += 1; continue
    c["linked"] += 1
    links.append({"ap_number": r["permit_number"], "bcad_prop_id": pid, "rule": "cosa_agol_point_in_parcel_classA",
                  "printed_key": r["buildsa"].get("key"), "printed_zip": r["buildsa"].get("zip"), "agol_address": [a["Address"] for a in r["agol"]],
                  "situs": situs[pid], "points": [[x["x"], x["y"], x["sha256"]] for x in r["pip"]], "first_vs_236": pid not in grp})
fp = {x["bcad_prop_id"] for x in links if x["first_vs_236"]}
p7 = set()
for f in ("mgo-leonvalley/sfx", "mgo-olmospark-redo/sfx", "mgo-cibolo/sfx"): p7 |= set(open(f"{N}/{f}/first_permit_issued.txt").read().split())
p7 |= set(json.load(open(f"{N}/lytle/out/summary.json"))["first_permit_issued"]) | set(open(f"{N}/one-edit/first_permit_net.txt").read().split())
if os.path.exists(f"{N}/bxcomat/out/first_permit_net.txt"): p7 |= set(open(f"{N}/bxcomat/out/first_permit_net.txt").read().split())
rep = {"counts": dict(c), "links": len(links), "properties": len({x["bcad_prop_id"] for x in links}), "first_vs_236": len(fp), "net_part7": len(fp - p7)}
with open(f"{OUT}/links.jsonl", "w") as f:
    for x in links: f.write(json.dumps(x) + "\n")
json.dump(rep, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(rep, indent=1))
for x in random.Random(7).sample(links, min(20, len(links))): print(x["ap_number"], "|", x["printed_key"], x["printed_zip"], "|", x["agol_address"][0], "->", x["bcad_prop_id"], x["situs"][:2], "FP" if x["first_vs_236"] else "")
