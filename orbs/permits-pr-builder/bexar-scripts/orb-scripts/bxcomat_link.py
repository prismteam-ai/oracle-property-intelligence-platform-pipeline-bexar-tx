"""BxCoMAT re-link (Oracle-approved #243 method), rule situs_bxcomat_unique. Measurement + candidate links (no staging here).
Index: normalized house number + street (+dirs, type) + zip -> PropIDs over every BxCoMAT row. Link only when every matching
row carries the same non-blank PropID and that PropID is an active County property (county7, not retired/merged).
Applied to rows the main linker and accepted rules leave unmatched; holdout per source on already-linked/published rows.
usage: bxcomat_link.py <bxcomat pages dir> <out dir> <phase: sa|buildsa|cities>"""
import collections, glob, importlib.machinery, importlib.util, json, os, random, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); PG, OUT, PH = sys.argv[1:4]; os.makedirs(OUT, exist_ok=True); N = f"{H}/bexar-in/next"
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm  # noqa: E402
spec = importlib.util.spec_from_loader("bsab", importlib.machinery.SourceFileLoader("bsab", f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build"))
BSA = importlib.util.module_from_spec(spec); spec.loader.exec_module(BSA)

def street(s):  # mgo_city_link.street: city and unit removed
    s = BSA.CITY_RE.sub("", " ".join((s or "").upper().replace(",", " ").split())).strip(" ,")
    return BSA.strip_trailing_unit(BSA.UNIT_RE.sub("", s).strip(" ,"))
def key(s):
    t = addr_norm.norm(street(s)).split()
    return " ".join(t) if len(t) >= 2 and re.fullmatch(r"\d+[A-Z]?", t[0]) else None

# ---- index ----
idx = collections.defaultdict(set); rows = 0; blank = 0
for f in glob.glob(f"{PG}/*.json"):
    for x in json.load(open(f))["features"]:
        a = x["attributes"]; rows += 1
        parts = [a.get(k) or "" for k in ("HOUSE_NUMB", "PreDir", "Street_Nam", "Street_Typ", "PostDir")]
        k = key(" ".join(p.strip() for p in parts if p and p.strip()))
        z = (a.get("ZIPCode") or "").strip()[:5]
        if not k or not re.fullmatch(r"\d{5}", z): continue
        pid = (a.get("PropID") or "").strip()
        pid = str(int(float(pid))) if re.fullmatch(r"\d+(\.0+)?", pid) and float(pid) > 0 else ""
        blank += not pid; idx[(k, z)].add(pid)
cp = pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text"]).to_pydict()
def retired(p, l):
    """BCAD legal text marks a retired account: merged INTO another PropID, '<pid>(D)', or '<year> DELETED'."""
    l = str(l or "").upper()
    if any(m != p for m in re.findall(r"\bINTO\s+(?:PID\s*#?\s*)?(\d{4,})", l)): return True
    return bool(re.search(rf"\b{p}\s*\(D\)|\d{{4}}\s*-?\s*DELETED\b|\bRETIRED\b|\bINACTIVE\b", l))
active = {str(p) for p, l in zip(cp["parcel_identifier"], cp["property_legal_description_text"]) if not retired(str(p), l)}
retired = len(cp["parcel_identifier"]) - len(active)
def link(addr, z):
    k = key(addr); z = (z or "")[:5]
    if not k or not re.fullmatch(r"\d{5}", z): return None, "no_number_or_zip"
    s = idx.get((k, z))
    if not s: return None, "no_bxcomat_row"
    if len(s) > 1 or "" in s: return None, "several_or_blank_propids"
    p = next(iter(s))
    if p not in active: return None, "propid_not_active"
    return p, "ok"

rep = {"bxcomat_rows": rows, "rows_blank_propid": blank, "index_keys": len(idx), "county_properties": len(cp["parcel_identifier"]), "retired_or_merged_dropped": retired}
pi = pq.read_table(f"{H}/bexar-data/atlas/pi236/property_improvement.parquet", columns=["permit_number", "request_identifier"])
pub = {str(x).strip() for c in pi.column_names for x in pi.column(c).to_pylist() if x}
grp = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/pi236/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))

def holdout(name, items):  # items: (address, zip, true pid)
    c = collections.Counter(); ex = []
    for a, z, t in items:
        p, why = link(a, z)
        if p is None: c["nolink:" + why] += 1
        elif p == str(t): c["same"] += 1
        else:
            c["different"] += 1
            if len(ex) < 10: ex.append([a, z, str(t), p])
    n = c["same"] + c["different"]
    rep.setdefault("holdout", {})[name] = {"n": n, "same": c["same"], "different": c["different"], "agreement": round(100 * c["same"] / n, 3) if n else None,
                                            "not_linked": {k: v for k, v in c.items() if k.startswith("nolink")}, "different_examples": ex}

# ---- holdouts ----
if PH == "sa":
  sa_links = [json.loads(l) for l in open(f"{H}/bexar-data/converted/_work/sa-permits/links.jsonl")]
  holdout("sa-legacy", [(x["key"], x["zip"], x["pid"]) for x in sa_links if x["permit_number"] in pub and x.get("zip")])
if PH == "buildsa":
  bl = [json.loads(l) for f in (f"{H}/bexar-data/converted3/_work/buildsa-permits/links.jsonl", f"{H}/bexar-data/converted6/_work/buildsa-p5/links.jsonl") for l in open(f)]
  holdout("buildsa", [(x["key"], x["zip"], x["pid"]) for x in bl if x["permit_number"] in pub and x.get("zip")])
CITIES = ["liveoak", "alamoheights", "terrellhills", "windcrest", "shavanopark", "olmospark", "hcv", "leonvalley", "cibolo"]
for c in (CITIES if PH == "cities" else []):
    d = f"{N}/mgo-{c}/sfx/links.jsonl"
    L = [json.loads(l) for l in open(d)]
    # part-6 cities are published in #236 (bare number from the MGO jurisdiction); LV/Cibolo links are staged, not published
    holdout(f"mgo-{c}", [(x["address"], x["zip"], x["bcad_prop_id"]) for x in L if x["rule"] in ("mgo-address-unique", "mgo-parcel+address")])

# ---- apply to unmatched rows ----
cand = []; app = collections.Counter()
one_edit = {json.loads(l)["ap_number"] for f in ("links-part7-sa.jsonl", "links-part7-buildsa.jsonl") for l in open(f"{H}/bexar-data/converted10/_work/{f}")}
def apply(src, recs):
    for r in recs:
        n = r["n"]
        # MGO rows come deduped by the linker (prefix + jurisdiction); bare MGO numbers collide across cities, so no bare check
        if not src.startswith("mgo-") and (n in pub or n in one_edit): app[f"{src}:published_or_staged"] += 1; continue
        app[f"{src}:unmatched"] += 1
        p, why = link(r["addr"], r["zip"]); app[f"{src}:{why}"] += 1
        if p: cand.append({"src": src, "permit_number": n, "address": r["addr"], "zip": r["zip"], "pid": p, "first_vs_236": p not in grp, **r.get("extra", {})})
if PH == "sa": apply("sa-legacy", ({"n": r["permit_number"], "addr": r["key"], "zip": r["zip"]} for r in map(json.loads, open(f"{H}/bexar-data/converted/_work/sa-permits/unlinked.jsonl")) if r["reason"] == "unmatched"))
if PH == "buildsa": apply("buildsa", ({"n": r["permit_number"], "addr": r["key"], "zip": r["zip"]} for r in map(json.loads, open(f"{H}/bexar-data/converted6/_work/buildsa-p5/unlinked.jsonl")) if r["reason"] == "unmatched"))
for c in (["liveoak", "alamoheights", "terrellhills", "windcrest", "shavanopark", "olmospark-redo", "hcv", "leonvalley", "cibolo"] if PH == "cities" else []):
    apply(f"mgo-{c}", ({"n": r["permit_number"], "addr": r["address"], "zip": r["zip"], "extra": {"status_class": r["status_class"], "work_type": r["work_type"], "raw_file": r["raw_file"]}}
                       for r in map(json.loads, open(f"{N}/mgo-{c}/bx/unlinked_unmatched.jsonl"))))
rep["apply"] = dict(sorted(app.items()))
p7 = set()
for f in ("mgo-leonvalley/sfx", "mgo-olmospark-redo/sfx", "mgo-cibolo/sfx"): p7 |= set(open(f"{N}/{f}/first_permit_issued.txt").read().split())
p7 |= set(json.load(open(f"{N}/lytle/out/summary.json"))["first_permit_issued"]) | set(open(f"{N}/one-edit/first_permit_net.txt").read().split())
held = set()
for root, _, fs in os.walk(N):
    if "/reg" in root or "unt-sa" in root or "one-edit" in root or root.endswith("/bx"): continue
    for f in fs:
        if f.startswith("first_permit") and f.endswith(".txt"): held |= set(open(os.path.join(root, f)).read().split())
iss = [x for x in cand if x.get("status_class", "issued") == "issued"]
fp = collections.defaultdict(set)
for x in iss:
    if x["first_vs_236"]: fp[x["src"]].add(x["pid"])
allfp = set().union(*fp.values()) if fp else set()
rep["candidates"] = {"links": len(iss), "by_src": dict(collections.Counter(x["src"] for x in iss)), "properties": len({x["pid"] for x in iss}),
                     "first_vs_236_by_src": {k: len(v) for k, v in fp.items()}, "first_vs_236": len(allfp),
                     "net_part7": len(allfp - p7), "net_part7_and_held": len(allfp - p7 - held)}
with open(f"{OUT}/candidates-{PH}.jsonl", "w") as f:
    for x in iss: f.write(json.dumps(x) + "\n")
json.dump(rep, open(f"{OUT}/summary-{PH}.json", "w"), indent=1); print(json.dumps(rep, indent=1))
