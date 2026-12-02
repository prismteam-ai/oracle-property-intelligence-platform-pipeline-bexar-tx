"""Per-source suffix-rule and demolition gains in a part 6 build: issued links, and first-permit properties that only the
suffix rule (or only the demolition rows) brings into the build (not in #214, not linked by any other rule or source in the
build, not in a held set). usage: p6_suffix_table.py <converted dir>"""
import collections, glob, json, os, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); C = sys.argv[1]; N = f"{H}/bexar-in/next"
pub = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/pi214/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
why = collections.defaultdict(set)  # pid -> reasons it is in the build
for line in open(f"{C}/_work/staged-6/links.jsonl"):
    r = json.loads(line); src = r["source"]
    if src == "mgo-connect": src = "mgo:" + r["key"].split("-")[1]
    why[str(r["pid"])].add((src, r["rule"]))
for f, t in (("links-part6-sa.jsonl", "sa"), ("links-part6-buildsa.jsonl", "buildsa")):
    for line in open(f"{C}/_work/{f}"):
        r = json.loads(line); why[str(r["bcad_prop_id"])].add((t, r["rule"].split(":")[0]))
held = set()
for f in glob.glob(f"{N}/**/first_permit*.txt", recursive=True):
    if "/mgo-" in f or "/t4/" in f or "/lv2124/" in f or "/units/" in f: continue
    held |= {x.strip() for x in open(f) if x.strip()}
demo = collections.defaultdict(set)
for d, p in (("mgo-olmospark", "OP"), ("mgo-hcv", "HCV")):
    for line in open(f"{N}/{d}/sfx/links.jsonl"):
        r = json.loads(line)
        if r.get("scope") == "demolition": demo[p].add(r["permit_number"])
out = {}
for src in sorted({s for v in why.values() for s, _ in v}):
    sfx = {p for p, v in why.items() if (src, "situs_suffix_omitted_unique") in v}
    links = 0
    for line in open(f"{C}/_work/staged-6/links.jsonl"):
        r = json.loads(line); s = "mgo:" + r["key"].split("-")[1] if r["source"] == "mgo-connect" else r["source"]
        links += s == src and r["rule"] == "situs_suffix_omitted_unique"
    if src in ("sa", "buildsa"):
        links = sum(1 for l in open(f"{C}/_work/links-part6-{src}.jsonl") if "situs_suffix_omitted_unique" in l)
    only = {p for p in sfx if p not in pub and p not in held and all(r == "situs_suffix_omitted_unique" for _, r in why[p])}
    if sfx: out[src] = {"suffix_links": links, "suffix_properties": len(sfx), "first_permit_only_by_suffix": len(only)}
# demolitions: link files carry the scope, the staged links carry the record key
for p, nums in demo.items():
    keys = {f"MGO-{p}-{n}" for n in nums}; pids = set(); bypid = collections.defaultdict(set)
    for line in open(f"{C}/_work/staged-6/links.jsonl"):
        r = json.loads(line)
        if r["source"] == "mgo-connect" and r["key"].startswith(f"MGO-{p}-"): bypid[str(r["pid"])].add(r["key"])
        if r["key"] in keys: pids.add(str(r["pid"]))
    only = {x for x in pids if x not in pub and x not in held and bypid[x] <= keys and len(why[x]) == 1}
    out[f"mgo:{p}:demolitions"] = {"kept_by_review": len(nums), "linked": sum(len(bypid[x] & keys) for x in pids), "properties": len(pids), "first_permit_only_by_demolition": len(only)}
json.dump(out, open(f"{C}/suffix-table.json", "w"), indent=1); print(json.dumps(out, indent=1))
