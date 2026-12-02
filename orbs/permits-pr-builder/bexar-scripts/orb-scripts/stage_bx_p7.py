"""Stage the BxCoMAT v2 links (Oracle rulings 2026-12-01) for part 7. Rule situs_bxcomat_unique; class exact | same_street_multiunit.
Inputs: ~/bexar-in/next/bxcomat/corrob-v2/candidates.jsonl (bxcomat_corrob.py with the directional/zip exclusion, 391011 dropped).
Writes link files per source + converted10/_work/staged-sources-7bx.json, and prints counts after dedupe."""
import collections, csv, json, os, re
import pyarrow.parquet as pq
H = os.path.expanduser("~"); N = f"{H}/bexar-in/next"; W = f"{H}/bexar-data/converted10/_work"; RULE = "situs_bxcomat_unique"
CLS = {"a": "exact", "3b": "same_street_multiunit"}
xs = [json.loads(l) for l in open(f"{N}/bxcomat/{os.environ.get('BX_RUN', 'corrob-v2')}/candidates.jsonl")]
assert not any(x["pid"] == "391011" for x in xs)
# Oracle 2026-12-01: 3b held after its legal cross-check found a 2nd disagreement (BX_CLASSES=a); cross_method_conflict permits dropped
KEEP_CLS = set(os.environ.get("BX_CLASSES", "a,3b").split(","))
XC = {(c["ns"], c["permit"]) for c in map(json.loads, open(f"{N}/xmethod/cross_method_conflicts.jsonl")) if c["staged_part7"]} if os.path.exists(f"{N}/xmethod/cross_method_conflicts.jsonl") else set()
def _ns(x):
    s, n = x["src"], x["permit_number"]
    if s == "sa-legacy": return ("sa", n)
    if s == "buildsa": return ("bsa", n)
    if s == "lv-report-2021-2024": return ("lv", n)
    if s == "converse-smartgov": return ("converse", n.removeprefix("CONVERSE-SG-"))
    c = n.split(":", 2)[1]; return ("lv" if s == "mgo-leonvalley" else f"mgo:{c.replace('-redo', '')}", n.split(":", 2)[2])
rep0 = {"held_3b_links": sum(x["class"] not in KEEP_CLS for x in xs), "dropped_cross_method_conflict": sum(_ns(x) in XC for x in xs)}
DROP_PIDS = {"541562"}  # Oracle: 3524 COPELAND stays dropped (cross_method_conflict)
rep0["dropped_pid_541562"] = sum(x["pid"] in DROP_PIDS for x in xs)
xs = [x for x in xs if x["class"] in KEEP_CLS and _ns(x) not in XC and x["pid"] not in DROP_PIDS]
rep = collections.Counter()

# ---- LV reports vs LV MGO, by permit number ----
lvmgo = {json.loads(l)["permit_number"].strip() for l in open(f"{N}/mgo-leonvalley/sfx/links.jsonl")}
lvmgo |= {x["permit_number"].split(":", 2)[2] for x in xs if x["src"] == "mgo-leonvalley"}
pi = pq.read_table(f"{H}/bexar-data/atlas/pi236/property_improvement.parquet", columns=["permit_number", "source_http_request"]).to_pydict()
lvrep_pub = {n for n, s in zip(*pi.values()) if n and s and "leonvalley" in s.replace("-", "").lower() and ".pdf" in s.lower()}
keep = []
for x in xs:
    if x["src"] == "lv-report-2021-2024" and x["permit_number"] in lvmgo: rep["dropped:lv_report_dup_of_lv_mgo"] += 1; continue
    if x["src"] == "mgo-leonvalley" and x["permit_number"].split(":", 2)[2] in lvrep_pub: rep["dropped:lv_mgo_dup_of_published_lv_report"] += 1; continue
    keep.append(x)
xs = keep

REPLAT = {"1314953": "BCAD 2020 replat (SAVOY BUILDING, NCB 106 LOT 41, plat 20001/1535) supersedes the legacy portal legal NCB 106 LOT 10"}
def prov(x):
    d = {"rule": RULE, "class": CLS[x["class"]], "printed": x["address"], "printed_zips": x["zips"], "situs": x["situs"]}
    if x["pid"] in REPLAT: d["note"] = REPLAT[x["pid"]]
    return d
by = collections.defaultdict(list)
for x in xs: by[x["src"]].append(x)
os.makedirs(f"{W}/bx7", exist_ok=True)

# ---- SA legacy / BuildSA: link files read by the builds (ap_number, bcad_prop_id, rule) ----
for s, f in (("sa-legacy", "sa"), ("buildsa", "buildsa")):
    with open(f"{W}/bx7/links-bx-{f}.jsonl", "w") as o:
        for x in by[s]: o.write(json.dumps({"ap_number": x["permit_number"], "bcad_prop_id": x["pid"], **prov(x)}) + "\n")
    base = [json.loads(l) for l in open(f"{W}/links-part7-{f}.jsonl")]
    extra = [json.loads(l) for l in open(f"{H}/workspace/.amp/in/orb-backup/cosa-out/links_cosa_permits_issued_xy.jsonl")] if f == "buildsa" else []
    LEG = f"{H}/bexar-in/next/legal-relink-partial/run/p7/links-legal-partial.jsonl"  # partial SA legal relink (4,230 jobs), net of #236/part 7
    if f == "sa" and os.path.exists(LEG) and not os.environ.get("NO_LEGAL"): extra = [json.loads(l) for l in open(LEG)]
    seen = set(); n = 0
    with open(f"{W}/bx7/links-part7-{f}-all.jsonl", "w") as o:
        for y in base + extra + [json.loads(l) for l in open(f"{W}/bx7/links-bx-{f}.jsonl")]:
            if y["ap_number"] in seen: rep[f"{f}:dup_ap_number"] += 1; continue
            seen.add(y["ap_number"]); o.write(json.dumps(y) + "\n"); n += 1
    rep[f"{f}:links_all"] = n

# ---- MGO cities: sender-format link rows (unlinked_unmatched + pid/rule), merged with the staged sfx links ----
MGO = {"mgo-leonvalley": ("Leon Valley", "LV", "leonvalley", "leon-valley", True), "mgo-olmospark-redo": ("Olmos Park", "OP", "olmospark-redo", "olmos-park", True),
       "mgo-liveoak": ("Live Oak", "LO", "liveoak", "live-oak", False), "mgo-alamoheights": ("Alamo Heights", "AH", "alamoheights", "alamo-heights", False),
       "mgo-windcrest": ("Windcrest", "WC", "windcrest", "windcrest", False), "mgo-cibolo": ("Cibolo", "CIB", "cibolo", "cibolo", True)}
cities = []
for src, (name, pfx, d, raw, staged) in MGO.items():
    rows = {r["permit_number"]: r for r in map(json.loads, open(f"{N}/mgo-{d}/bx/unlinked_unmatched.jsonl"))}
    out = [json.loads(l) for l in open(f"{N}/mgo-{d}/sfx/links.jsonl")] if staged else []
    for x in by.get(src, []):
        n = x["permit_number"].split(":", 2)[2]; out.append(rows[n] | {"bcad_prop_id": x["pid"], **prov(x)})
    if not by.get(src) and not staged: continue
    os.makedirs(f"{N}/mgo-{d}/p7", exist_ok=True)
    with open(f"{N}/mgo-{d}/p7/links.jsonl", "w") as o:
        for r in out: o.write(json.dumps(r) + "\n")
    rep[f"{src}:links_file_rows"] = len(out)
    cities.append({"name": name, "prefix": pfx, "links": f"{N}/mgo-{d}/p7/links.jsonl", "receipts": f"{N}/mgo-{d}/x/receipts.jsonl", "raw": f"{N}/mgo-{d}/x/raw/{raw}"})

# ---- LV reports (leon_valley loader: links.csv) ----
parsed = {(r["file"], r["project"].strip()): r for r in csv.DictReader(open(f"{N}/lv2124/in/permits_parsed.csv"))}
unl = {r["permit_number"]: r for r in map(json.loads, open(f"{N}/lv2124/bx/unlinked_unmatched.jsonl"))}
os.makedirs(f"{N}/lv2124/p7", exist_ok=True)
with open(f"{N}/lv2124/p7/links.csv", "w", newline="") as o:
    w = csv.DictWriter(o, ["ap_number", "bcad_prop_id", "rule", "class", "app_type", "status", "created", "issued", "source_pdf", "address"]); w.writeheader()
    for x in by.get("lv-report-2021-2024", []):
        u = unl[x["permit_number"]]; p = parsed[(u["source_pdf"], x["permit_number"])]
        w.writerow({"ap_number": x["permit_number"], "bcad_prop_id": x["pid"], "rule": RULE, "class": CLS[x["class"]], "app_type": p["type"],
                    "status": p["status"], "created": p["created"], "issued": p["issued"], "source_pdf": p["file"], "address": p["address"]})

# ---- Converse (converse_smartgov loader with cfg links: only these permits) ----
os.makedirs(f"{N}/converse/p7", exist_ok=True)
with open(f"{N}/converse/p7/links.jsonl", "w") as o:
    for x in by.get("converse-smartgov", []):
        o.write(json.dumps({"permit_number": x["permit_number"].removeprefix("CONVERSE-SG-"), "bcad_prop_id": x["pid"], **prov(x)}) + "\n")

cfg = json.load(open(f"{W}/staged-sources-7.json"))
cfg["mgo"]["cities"] = cities
if by.get("lv-report-2021-2024"):
    cfg["leon-valley"] = {"links": f"{N}/lv2124/p7/links.csv", "receipts": f"{N}/lv2124/receipts", "archive": "T-01a225e5 bexar-reports/leonvalley (2021-2024)"}
if by.get("converse-smartgov"):
    c6 = json.load(open(f"{H}/bexar-data/converted8/_work/staged-sources-6.json"))["converse-smartgov"]
    cfg["converse-smartgov"] = c6 | {"published_pi": f"{H}/bexar-data/atlas/pi236", "links": f"{N}/converse/p7/links.jsonl"}
MV = f"{N}/xmethod/published-moves.jsonl"  # Oracle 2026-12-01: published SA permits on the wrong parcel (bare-street W SUMMIT bug)
if os.path.exists(MV):  # group/index: the rebuilt #236 published dir in the final build; the 10-property fixture for dry runs
    PG = os.environ.get("PUB_GROUP", f"{N}/xmethod/pub236-mini")
    cfg["published-moves"] = {"links": MV, "tables": f"{H}/bexar-data/atlas/pi236", "group": f"{PG}/props", "index": f"{PG}/index.jsonl",
                               "rule_prefix": "move", "drop_published_permits": f"{N}/xmethod/drop-published-permits.tsv"}
json.dump(cfg, open(f"{W}/staged-sources-7bx.json", "w"), indent=1)

# ---- counts ----
CS = f"{H}/workspace/.amp/in/orb-backup/cosa-share"
grp = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/pi236/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
p7 = set(open(f"{CS}/part7_first_permit_props.txt").read().split()); held = set(open(f"{CS}/held_first_permit_props.txt").read().split())
old = grp | p7 | held
res = {}
for c in ("a", "3b"):
    ys = [x for x in xs if x["class"] == c]
    res[CLS[c]] = {"links": len(ys), "properties": len({x["pid"] for x in ys}),
                   "net_first": len({x["pid"] for x in ys if x["pid"] not in old}),
                   "net_first_by_src": dict(collections.Counter(s for s, p in {(x["src"], x["pid"]) for x in ys if x["pid"] not in old}))}
allnet = sorted({x["pid"] for x in xs if x["pid"] not in old}, key=int)
open(f"{W}/bx7/first_permit_net.txt", "w").write("\n".join(allnet) + "\n")
res["net_first_total"] = len(allnet); res["links_total"] = len(xs); res["counts"] = dict(rep) | rep0
json.dump(res, open(f"{W}/bx7/staged-summary.json", "w"), indent=1); print(json.dumps(res, indent=1))
