"""Linker gap from the class B check: 47,533 situs rows carry the city in the key and no zip
('5402 SAN PEDRO AVE SAN ANTONIO', ''), so a street+zip lookup never reaches them. Rule: a row the current
linker leaves unmatched links when its normalized number+street equals the city-stripped situs of exactly one
parcel countywide, and that parcel's situs has no zip. usage: nozip_situs.py <rows.jsonl> <out-dir>"""
import collections, json, os, random, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
sys.path.insert(0, f"{H}/workspace/.amp/in/orb-backup")
import addr_norm, situs_link
A = f"{H}/bexar-data/atlas/county6"; PI = f"{H}/bexar-data/atlas/pi214"; OUT = sys.argv[2]; os.makedirs(OUT, exist_ok=True)
import importlib.machinery, importlib.util
spec = importlib.util.spec_from_loader("bsab", importlib.machinery.SourceFileLoader("bsab", f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build"))
BSA = importlib.util.module_from_spec(spec); sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/vendor/oracle-bexar/common"); spec.loader.exec_module(BSA)
idx = situs_link.SitusIndex(f"{A}/situs.tsv", "norm")
by = collections.defaultdict(set); nozip = set(); sit = {}
for line in open(f"{A}/situs.tsv"):
    k, z, p, _ = line.rstrip("\n").split("\t")
    s = addr_norm.norm(BSA.CITY_RE.sub("", k).strip(" ,")); by[s].add(p); sit[p] = k
    if not z: nozip.add(p)
grp = set(pq.read_table(f"{PI}/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
held = set()
for f in (f"{H}/bexar-in/next/units/final/first_permit_property_ids.txt", f"{H}/bexar-in/next/lv2124/out/first_permit_property_ids.txt", "/tmp/bsb_fp.txt"):
    held |= set(open(f).read().split())
held |= {r["bcad_prop_id"] for r in map(json.loads, open(f"{H}/bexar-in/next/ossf/bexar-candidate-ossf-dated.jsonl"))} - grp
held |= {str(r["parcel_identifier"]) for n in ("sa_legacy_rename_relinks", "sa_legacy_pip_relinks_classA") for r in map(json.loads, open(f"{H}/bexar-in/next/sa-relink/in/{n}.jsonl"))} - grp
held |= {r["link"]["prop_id"] for r in map(json.loads, open(f"{H}/bexar-in/next/fm-occ/in/fm_permit_events_linked.jsonl"))} - grp
st = collections.Counter(); links = []
for line in open(sys.argv[1]):
    r = json.loads(line)
    if r["pub"]: continue
    if r["src"] == "sa-legacy": key = r["key"]
    else:
        key = BSA.strip_trailing_unit(BSA.UNIT_RE.sub("", r["street"]).strip(" ,"))
    if not re.match(r"\d+[A-Z]?\s+\S", key): continue
    cands, basis, why = idx.link(key, r["zip"], True)
    if why != "unmatched": continue
    st[(r["src"], "unmatched")] += 1
    c = by.get(addr_norm.norm(key), set())
    if len(c) == 1 and next(iter(c)) in nozip:
        p = next(iter(c)); st[(r["src"], "linked")] += 1
        links.append({"src": r["src"], "n": r["n"], "key": key, "zip": r["zip"], "pid": p, "situs": sit[p], "first_permit": p not in grp, "raw": r["raw"]})
    elif len(c) > 1: st[(r["src"], "ambiguous")] += 1
fp = {x["pid"] for x in links if x["first_permit"]}
sm = {"counts": {f"{a}|{b}": v for (a, b), v in sorted(st.items())}, "permits": len(links), "properties": len({x['pid'] for x in links}),
      "first_permit_vs_214": len(fp), "net_of_held": len(fp - held), "by_src_fp": dict(collections.Counter(x["src"] for x in links if x["first_permit"]))}
json.dump(sm, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(sm, indent=1))
with open(f"{OUT}/links.jsonl", "w") as f:
    for x in links: f.write(json.dumps(x) + "\n")
open(f"{OUT}/first_permit_property_ids.txt", "w").write("\n".join(sorted(fp - held, key=int)) + "\n")
fpl = [x for x in links if x["first_permit"]]
for x in random.Random(30).sample(fpl, min(30, len(fpl))):
    print(x["src"], x["n"], "|", x["key"], x["zip"], "|", x["pid"], x["situs"], "|", str(x["raw"])[:50])
