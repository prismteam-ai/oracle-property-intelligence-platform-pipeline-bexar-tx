"""Part 7 cross-method conflict sweep (Oracle 2026-12-01): a permit two methods link to different parcels is dropped from both
and logged as cross_method_conflict. Namespaces: sa (legacy A/P#), bsa (BuildSA record), lv (Leon Valley number: reports + MGO),
mgo:<city>, converse. Methods = every link source we hold, published or staged. Writes <out>/cross_method_conflicts.jsonl and summary.
usage: cross_method_sweep.py <out dir>"""
import collections, csv, gzip, json, os, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
N = f"{H}/bexar-in/next"; W10 = f"{H}/bexar-data/converted10/_work"; B = f"{N}/bxcomat/corrob-v4"
links = collections.defaultdict(lambda: collections.defaultdict(set))  # (ns, permit) -> pid -> {methods}
def add(ns, n, p, m):
    if n and p: links[(ns, str(n).strip())][str(p).strip()].add(m)

# ---- #236 published ----
pi = pq.read_table(f"{H}/bexar-data/atlas/pi236/property_improvement.parquet", columns=["permit_number", "request_identifier", "source_http_request", "property_cid"]).to_pydict()
par = pq.read_table(f"{H}/bexar-data/atlas/pi236/parcel.parquet", columns=["property_cid", "parcel_identifier"]).to_pydict()
c2p = dict(zip(par["property_cid"], map(str, par["parcel_identifier"])))
HOST = {"legacypermitdataportal.sanantonio.gov": "sa", "data.sanantonio.gov": "bsa", "aca-prod.accela.com": "bsa",
        "www.leonvalleytexas.gov": "lv", "web.archive.org": "lv", "ci-converse-tx.smartgovcommunity.com": "converse"}
for n, r, s, pc in zip(*pi.values()):
    ns = next((v for k, v in HOST.items() if k in (s or "")), None)
    if ns == "lv" and "leonvalley" not in (s or "").replace("-", "").lower(): ns = None
    if ns: add(ns, n or r, c2p.get(pc), "published_236")

# ---- SA legacy ----
for x in map(json.loads, open(f"{H}/bexar-data/converted/_work/sa-permits/links.jsonl")): add("sa", x["permit_number"], x["pid"], f"sa_linker:{x['basis']}")
for x in map(json.loads, open(f"{H}/bexar-data/converted9/_work/links-part6-sa.jsonl")): add("sa", x["ap_number"], x["bcad_prop_id"], x["rule"])
for f in ("sa_legacy_pip_relinks_classA", "sa_legacy_rename_relinks"):
    for x in map(json.loads, open(f"{N}/sa-relink/in/{f}.jsonl")): add("sa", x["permit_number"], x["parcel_identifier"], f)
for x in map(json.loads, gzip.open(f"{N}/legal-relink-partial/run/stage/links-sa-legacy-legal.jsonl.gz", "rt")): add("sa", x["ap_number"], x["bcad_prop_id"], "sa-legacy-legal-ncb-blk-lot")
for x in map(json.loads, open(f"{H}/bexar-in/part5/relink/x/relinks.jsonl")):
    if x.get("source") != "demo": add("sa", x.get("ap"), x.get("new_pid"), "retired_relink_part5")
# ---- BuildSA ----
for f in (f"{H}/bexar-data/converted3/_work/buildsa-permits/links.jsonl", f"{H}/bexar-data/converted6/_work/buildsa-p5/links.jsonl"):
    for x in map(json.loads, open(f)): add("bsa", x["permit_number"], x["pid"], f"buildsa_linker:{x.get('basis')}")
for x in map(json.loads, open(f"{H}/workspace/.amp/in/orb-backup/cosa-out/links_cosa_permits_issued_xy.jsonl")): add("bsa", x["ap_number"], x["bcad_prop_id"], x["rule"])
# ---- one-edit (SA + BuildSA) ----
for s, ns in (("sa", "sa"), ("buildsa", "bsa")):
    for x in map(json.loads, open(f"{W10}/links-part7-{s}.jsonl")): add(ns, x["ap_number"], x["bcad_prop_id"], x["rule"])
# ---- BxCoMAT v4 candidates (all staged classes) ----
CITY = {"mgo-leonvalley": "lv"}
for x in map(json.loads, open(f"{B}/candidates.jsonl")):
    s, n = x["src"], x["permit_number"]; m = f"situs_bxcomat_unique:{x['class']}"
    if s == "sa-legacy": add("sa", n, x["pid"], m)
    elif s == "buildsa": add("bsa", n, x["pid"], m)
    elif s == "lv-report-2021-2024": add("lv", n, x["pid"], m)
    elif s == "converse-smartgov": add("converse", n.removeprefix("CONVERSE-SG-"), x["pid"], m)
    elif s == "hollywood-park-report": add("hp", n, x["pid"], m)
    else:
        c = n.split(":", 2)[1]; add(CITY.get(s, f"mgo:{c.replace('-redo', '')}"), n.split(":", 2)[2], x["pid"], m)
# ---- MGO sfx links, LV reports, Converse staged-6 ----
for c in ("liveoak", "alamoheights", "terrellhills", "windcrest", "shavanopark", "olmospark", "olmospark-redo", "hcv", "leonvalley", "cibolo"):
    ns = "lv" if c == "leonvalley" else f"mgo:{c.replace('-redo', '')}"
    for x in map(json.loads, open(f"{N}/mgo-{c}/sfx/links.jsonl")):
        if x.get("status_class", "issued") == "issued": add(ns, x["permit_number"], x["bcad_prop_id"], f"mgo:{x['rule']}")
for r in csv.DictReader(open(f"{N}/lv2124/out/links.csv", encoding="utf-8-sig")): add("lv", r["ap_number"], r["bcad_prop_id"], "lv_report:" + r["rule"])
for x in map(json.loads, open(f"{H}/bexar-data/converted8/_work/staged-6/links.jsonl")):
    if x["source"] == "converse-smartgov": add("converse", x["key"].removeprefix("CONVERSE-SG-"), x["pid"], "converse:" + x["rule"])
    if x["source"] == "leon-valley-report": add("lv", x["key"], x["pid"], "lv_report:" + x["rule"])

# ---- v2 rules (Oracle 2026-12-01) ----
# a) published records copied to a condo unit (part 6 unit rule) stay on the source property too (merge never drops; the tables
#    export keeps one row per record CID): the #214 property and the copy's unit are both published.
pi214 = pq.read_table(f"{H}/bexar-data/atlas/pi214/property_improvement.parquet", columns=["permit_number", "property_cid"]).to_pydict()
par214 = pq.read_table(f"{H}/bexar-data/atlas/pi214/parcel.parquet", columns=["property_cid", "parcel_identifier"]).to_pydict()
c2p214 = dict(zip(par214["property_cid"], map(str, par214["parcel_identifier"])))
copied = {x["key"]: x["pid"] for x in map(json.loads, open(f"{H}/bexar-data/converted8/_work/staged-6/links.jsonl")) if x["source"] == "published-copy"}
for n, pc in zip(*pi214.values()):
    if n in copied: add("sa", n, c2p214.get(pc), "published_236")
# b) bare-street fix: the old linker's number+directional-only bare links are superseded; moved/dropped published permits
fixed = {json.loads(l)["permit_number"]: json.loads(l) for l in open(f"{N}/xmethod/bare_dir_fix.jsonl")}
for n, x in fixed.items():
    d = links[("sa", n)]
    for p in list(d):
        d[p] -= {"published_236"} | {m for m in d[p] if m.startswith("sa_linker:bare")}
        if not d[p]: del d[p]
    if x["class"] == "wrong_move": add("sa", n, x["right_pid"], "published_236")
for l in open(f"{N}/xmethod/drop-published-permits.tsv"):
    p, n = l.rstrip("\n").split("\t")
    if n not in fixed:
        links[("sa", n)].get(p, set()).discard("published_236")
        links[("sa", n)] = collections.defaultdict(set, {q: m for q, m in links[("sa", n)].items() if m})
# a2) the unit copy is the same record as on its master: not a second parcel claim
for n, up in copied.items():
    d = links.get(("sa", n))
    if d and up in d and any("published_236" in m for q, m in d.items() if q != up): del d[up]
# a3) dropped (pid, permit) pairs lose all published evidence, including the published class-A / rename relinks
for l in open(f"{N}/xmethod/drop-published-permits.tsv"):
    p, n = l.rstrip("\n").split("\t")
    if n not in fixed and p in links.get(("sa", n), {}): del links[("sa", n)][p]
# a4) Oracle ruling: 541562 dropped from 3b
for k, d in links.items():
    if "541562" in d:
        d["541562"] = {m for m in d["541562"] if not m.startswith("situs_bxcomat_unique")}
        if not d["541562"]: del d["541562"]
# c) a link to a parcel that is not in the County group (retired) is no evidence of another parcel
c7 = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
for k, d in links.items():
    for p in [p for p in d if p not in c7 and "published_236" not in d[p]]: del d[p]
# legal-relink candidates that fail their own street check are never in the staged legal links used here (rule: excluded)

# ---- part 7 staged keys ----
staged = collections.defaultdict(set)
for x in map(json.loads, open(f"{W10}/bx7/links-part7-sa-all.jsonl")): staged[("sa", x["ap_number"])].add(x["rule"])
for x in map(json.loads, open(f"{W10}/bx7/links-part7-buildsa-all.jsonl")): staged[("bsa", x["ap_number"])].add(x["rule"])
for c in ("leonvalley", "olmospark-redo", "liveoak", "alamoheights", "windcrest", "cibolo"):
    f = f"{N}/mgo-{c}/p7/links.jsonl"
    if os.path.exists(f):
        for x in map(json.loads, open(f)): staged[("lv" if c == "leonvalley" else f"mgo:{c.replace('-redo', '')}", x["permit_number"])].add(x["rule"])
for r in csv.DictReader(open(f"{N}/lv2124/p7/links.csv")): staged[("lv", r["ap_number"])].add(r["rule"])
for x in map(json.loads, open(f"{N}/converse/p7/links.jsonl")): staged[("converse", x["permit_number"])].add(x["rule"])

conf = []
for k, d in links.items():
    if len(d) > 1:
        conf.append({"ns": k[0], "permit": k[1], "parcels": {p: sorted(m) for p, m in d.items()}, "staged_part7": k in staged,
                     "staged_rules": sorted(staged.get(k, ())), "published_236": any("published_236" in m for m in d.values()),
                     "reason": "cross_method_conflict"})
st = collections.Counter((x["ns"].split(":")[0], x["staged_part7"]) for x in conf)
pairs = collections.Counter(tuple(sorted({m.split(":")[0] for ms in x["parcels"].values() for m in ms})) for x in conf if x["staged_part7"])
with open(f"{OUT}/cross_method_conflicts.jsonl", "w") as f:
    for x in conf: f.write(json.dumps(x) + "\n")
rep = {"keys": len(links), "conflicts": len(conf), "by_ns_staged": {f"{a}|staged={b}": v for (a, b), v in sorted(st.items())},
       "staged_conflict_method_sets": {"+".join(k): v for k, v in pairs.most_common()}}
json.dump(rep, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(rep, indent=1))
