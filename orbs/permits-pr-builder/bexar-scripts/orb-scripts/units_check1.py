"""Check 1: fresh random 30 of the situs-unit-only links (units/final/links.jsonl rule=situs-unit), with the
permit's own address (rows.jsonl), the target property's situs and legal description, and the street link."""
import json, os, random, collections, pyarrow.parquet as pq
H = os.path.expanduser("~"); N = f"{H}/bexar-in/next/units"
L = [json.loads(l) for l in open(f"{N}/final/links.jsonl")]
S = [x for x in L if x["rule"] == "situs-unit"]
want = {(x["src"], str(x["n"])) for x in S}
rows = {}
for l in open(f"{N}/rows.jsonl"):
    r = json.loads(l)
    k = (r["src"], str(r["n"]))
    if k in want: rows[k] = r
sit = {}
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t"); sit.setdefault(pid, []).append((k, z))
lg = dict(zip(*pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text"]).to_pydict().values()))
print("situs-unit links", len(S), "properties", len({x["pid"] for x in S}), "first-permit props", len({x["pid"] for x in S if x["first_permit"]}),
      collections.Counter((x["src"], x["pub"]) for x in S))
random.seed(20261130)
for i, x in enumerate(random.sample(S, 30), 1):
    r = rows.get((x["src"], str(x["n"])), {})
    print(f"{i:2d} {x['src']} {x['n']} pub={x['pub']} | permit: {r.get('key') or r.get('street')} unit={r.get('unit')} zip={r.get('zip')} raw={str(r.get('raw'))[:60]!r}")
    print(f"     -> {x['pid']} situs={sit.get(x['pid'])} legal={lg.get(x['pid'])!r}")
