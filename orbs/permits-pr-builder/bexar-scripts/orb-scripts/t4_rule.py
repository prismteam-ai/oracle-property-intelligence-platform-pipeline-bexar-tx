"""Rule 'suffix-omitted': the permit's street key equals a County situs key minus its final street suffix
(6650 WALNUT VALLEY -> 6650 WALNUT VALLEY DR), same zip, exactly one property. Fixes names ending in a
suffix-like word (VALLEY, HOLLOW, PLACE, MANOR), which addr_norm.bare() cuts. Holdout on published permits.
Out: ~/bexar-in/next/t4/rule/{summary.json,links.jsonl,t4_links.jsonl}"""
import collections, csv, gzip, json, os, random, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); L = f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib"
sys.path.insert(0, L); import addr_norm, situs_link  # noqa
import importlib.machinery, importlib.util
spec = importlib.util.spec_from_loader("bsab", importlib.machinery.SourceFileLoader("bsab", f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build"))
BSA = importlib.util.module_from_spec(spec); spec.loader.exec_module(BSA)
OUT = f"{H}/bexar-in/next/t4/rule"; os.makedirs(OUT, exist_ok=True)
sp = lambda s: " ".join(s.upper().split())
idx = situs_link.SitusIndex(f"{H}/bexar-data/atlas/county7/situs.tsv", "norm+bare")
rule = collections.defaultdict(set)
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t")
    if z and addr_norm.has_suffix(k):
        b = sp(addr_norm.bare(k))
        if b != sp(k) and re.match(r"\d+[A-Z]?\s+\S", b): rule[(b, z)].add(pid)
pc = pq.read_table(f"{H}/bexar-data/atlas/pi214/parcel.parquet", columns=["property_cid", "parcel_identifier"]).to_pydict()
c2p = dict(zip(pc["property_cid"], map(str, pc["parcel_identifier"])))
t = pq.read_table(f"{H}/bexar-data/atlas/pi214/property_improvement.parquet", columns=["permit_number", "property_cid"]).to_pydict()
pubp = collections.defaultdict(set)
for n, c in zip(t["permit_number"], t["property_cid"]): pubp[str(n).strip()].add(c2p.get(c))
grp = set(c2p.values())
t4 = {r["pid"] for r in csv.DictReader(gzip.open(f"{H}/bexar-in/next/t4/in/t4_parcels_cosa.csv.gz", "rt")) if r["in_cosa"] in ("1", "true", "True")}
h = collections.Counter(); hbad = []; h2 = collections.Counter(); hbad2 = []; a2 = collections.defaultdict(list); st = collections.Counter(); links = []
for line in open(f"{H}/bexar-in/next/units/rows.jsonl"):
    r = json.loads(line)
    if r["src"] == "lv2124": continue
    key = r["key"] if r["src"] == "sa-legacy" else BSA.strip_trailing_unit(BSA.UNIT_RE.sub("", r["street"]).strip(" ,"))
    key = sp(key); z = r["zip"]
    if not z or not re.match(r"\d+[A-Z]?\s+\S", key): continue
    c = rule.get((key, z))
    if not c: continue
    if r["pub"]:
        if len(c) != 1: h["ambiguous"] += 1; continue
        ok = next(iter(c)) in pubp.get(str(r["n"]), ())
        h["same" if ok else "different"] += 1
        if idx.link(key, z, True)[2] is not None:  # the population the rule adds: main linker cannot link
            h2["same" if ok else "different"] += 1; a2[(key, z)].append(ok)
            if not ok and len(hbad2) < 25 and all(b[2] != key for b in hbad2):
                hbad2.append((r["src"], r["n"], key, z, next(iter(c)), sorted(x for x in pubp.get(str(r["n"]), ()) if x)))
        if not ok and len(hbad) < 20: hbad.append((r["src"], r["n"], key, z, next(iter(c)), sorted(x for x in pubp.get(str(r["n"]), ()) if x)))
        continue
    cands, basis, why = idx.link(key, z, True)
    if why is None: st["main_linker_links"] += 1; continue
    if len(c) != 1: st["rule_ambiguous"] += 1; continue
    pid = next(iter(c)); st[f"{r['src']}:linked"] += 1
    links.append({"src": r["src"], "n": r["n"], "key": key, "zip": z, "pid": pid, "main_reason": why,
                  "first_permit": pid not in grp, "t4_in_city": pid in t4})
n = h["same"] + h["different"]
n2 = h2["same"] + h2["different"]; da = [sum(v) / len(v) >= .5 for v in a2.values()]
res = {"holdout": {**h, "agreement": round(h["same"] / n, 5) if n else None, "examples_different": hbad[:5]},
       "holdout_main_unlinked": {**h2, "agreement": round(h2["same"] / n2, 5) if n2 else None, "distinct_addresses": len(da),
                                 "distinct_agreement": round(sum(da) / len(da), 5) if da else None, "examples_different": hbad2}, "unpublished": dict(st),
       "links": len(links), "properties": len({x["pid"] for x in links}),
       "first_permit_properties": len({x["pid"] for x in links if x["first_permit"]}),
       "t4_in_city_links": sum(x["t4_in_city"] for x in links),
       "t4_in_city_first_permit_properties": len({x["pid"] for x in links if x["t4_in_city"] and x["first_permit"]}),
       "t4_in_city_set": len(t4)}
with open(f"{OUT}/links.jsonl", "w") as f:
    for x in links: f.write(json.dumps(x) + "\n")
json.dump(res, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(res, indent=1))
