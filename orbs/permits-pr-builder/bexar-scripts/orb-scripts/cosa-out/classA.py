"""COSA AGOL Permits_Issued point-in-parcel + class A rule (adapted from the builder's cosa_agol_classA.py draft).
A permit links when: every AGOL point for it falls in exactly one parcel, all points the same parcel, the parcel is an active
County property (county7 legal has no MERGE/RETIRE/INACTIVE/DELETED); every AGOL address and (when given) the BuildSA printed
address have the same house number + street as that parcel's County situs (addr_norm; zip may differ; a directional the
permit omits is allowed).
usage: classA.py <mode unlinked|holdout> <out-dir>"""
import collections, glob, gzip, json, os, re, sys
import pyarrow.parquet as pq
B = os.path.dirname(os.path.abspath(__file__)) + "/.."; S = f"{B}/cosa-share"
sys.path.insert(0, f"{B}/cosa-run/lib")
import addr_norm  # noqa: E402
MODE, OUT = sys.argv[1:3]; os.makedirs(OUT, exist_ok=True)
DIRS = set(addr_norm.DIR_ABBR)

def toks(s):
    s = re.sub(r",.*$", "", " ".join(str(s or "").upper().split()))  # AGOL "243 BURKE AVE, City of San Antonio, TX 78225"
    t = addr_norm.norm(s).split() if s else []
    return t if len(t) >= 2 and re.fullmatch(r"\d+[A-Z]?", t[0]) else None

def same(a, b):  # a = permit address tokens, b = situs tokens
    if not a or not b or a[0] != b[0]: return False
    if a == b: return True
    return not (set(a) & DIRS) and [x for x in a if x not in DIRS] == [x for x in b if x not in DIRS]

situs = collections.defaultdict(list)
for l in gzip.open(f"{S}/county7_situs.tsv.gz", "rt"):
    k, z, p, _ = l.rstrip("\n").split("\t"); situs[p].append(k)
lg = pq.read_table(f"{S}/county7_legal.parquet").to_pydict()
active = {str(p) for p, l in zip(lg["parcel_identifier"], lg["property_legal_description_text"]) if not re.search(r"MERGE|RETIRE|INACTIVE|DELETED", str(l or "").upper())}
grp = set(map(str, pq.read_table(f"{S}/pi236_parcel_ids.parquet").column(0).to_pylist()))
pts = {}
for f in ("pts.jsonl", "pts_holdout.jsonl"):
    if os.path.exists(f"{B}/cosa-run/{f}"):
        for l in open(f"{B}/cosa-run/{f}"): r = json.loads(l); pts[(r["x"], r["y"])] = r
ag = collections.defaultdict(list)
for f in glob.glob(f"{B}/agol/pages/*.json"):
    for x in json.load(open(f))["features"]: ag[(x["attributes"]["Permit_Number"] or "").strip()].append(x["attributes"])

rows = []  # (permit, buildsa printed key or None, buildsa zip, expected pid or None)
if MODE == "unlinked":
    for l in open(f"{S}/buildsa_still_unlinked.jsonl"):
        r = json.loads(l)
        if r["permit_number"] in ag: rows.append((r["permit_number"], r.get("key"), r.get("zip"), None))
else:
    exp = collections.defaultdict(set)
    for r in pq.read_table(f"{S}/pi236_permit_parcel.parquet").to_pylist():
        if r["source_host"] == "aca-prod.accela.com":
            for k in (r["permit_number"], r["request_identifier"]):
                if k: exp[str(k).strip()].add(str(r["parcel_identifier"]))
    for n, e in sorted(exp.items()):
        if n in ag: rows.append((n, None, None, e))

c = collections.Counter(); links = []
for n, key, zp, exp in rows:
    c["rows"] += 1
    pp = sorted({(a["X_COORD"], a["Y_COORD"]) for a in ag[n] if a["X_COORD"] and a["Y_COORD"]})
    if not pp: c["no_point"] += 1; continue
    if any(p not in pts for p in pp): c["point_not_queried"] += 1; continue
    hits = [tuple(sorted({q["PropID"] for q in pts[p]["parcels"] if q["PropID"] and not q["PropID"].startswith("-")})) for p in pp]
    if any(len(h) != 1 for h in hits): c["point_not_in_exactly_one_parcel"] += 1; continue
    if len(set(hits)) != 1: c["points_disagree"] += 1; continue
    pid = hits[0][0]
    if pid not in active: c["parcel_not_active"] += 1; continue
    sit = [t for t in (toks(s) for s in situs[pid]) if t]
    ak = [toks(a["Address"]) for a in ag[n]]
    if MODE == "unlinked":
        bk = toks(key)
        if not bk: c["buildsa_no_numbered_address"] += 1; continue
        if not any(same(bk, s) for s in sit): c["buildsa_address_disagrees_with_parcel"] += 1; continue
    if not all(a and any(same(a, s) for s in sit) for a in ak): c["agol_address_disagrees_with_parcel"] += 1; continue
    c["linked"] += 1
    x = {"ap_number": n, "bcad_prop_id": pid, "rule": "cosa_agol_point_in_parcel_classA", "tag": "cosa_permits_issued_xy",
         "printed_key": key, "printed_zip": zp, "agol_address": sorted({a["Address"] for a in ag[n]}),
         "agol_objectids": sorted(a["OBJECTID"] for a in ag[n]), "situs": situs[pid],
         "points": [{"x": p[0], "y": p[1], "pip_sha256": pts[p]["sha256"]} for p in pp], "first_vs_236": pid not in grp}
    if exp is not None:
        x["published_parcel"] = sorted(exp); x["agree"] = pid in exp; c["agree" if x["agree"] else "disagree"] += 1
    links.append(x)
rep = {"mode": MODE, "counts": dict(c), "links": len(links), "properties": len({x["bcad_prop_id"] for x in links})}
if MODE == "unlinked":
    fp = {x["bcad_prop_id"] for x in links if x["first_vs_236"]}
    p7 = set(open(f"{S}/part7_first_permit_props.txt").read().split()); held = set(open(f"{S}/held_first_permit_props.txt").read().split())
    rep.update({"first_vs_236": len(fp), "net_of_part7": len(fp - p7), "net_of_part7_and_held": len(fp - p7 - held)})
else:
    rep["agreement"] = round(c["agree"] / max(1, c["linked"]), 4)
with open(f"{OUT}/links.jsonl", "w") as f:
    for x in links: f.write(json.dumps(x) + "\n")
json.dump(rep, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(rep, indent=1))
