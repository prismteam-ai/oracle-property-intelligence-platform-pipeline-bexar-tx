"""Recovered links under the filter-1 narrowing: v3 candidates not in v2; plus v2 links lost; 30-link hand-check sample (>=15 first)."""
import json, os, random, collections
import pyarrow.parquet as pq
H = os.path.expanduser("~"); B = f"{H}/bexar-in/next/bxcomat"; OLD, NEW, BASE = os.environ["OLD"], os.environ["NEW"], os.environ["BASE"]
v2 = {(x["src"], x["permit_number"]): x for x in map(json.loads, open(f"{B}/{OLD}/candidates.jsonl"))}
v3 = {(x["src"], x["permit_number"]): x for x in map(json.loads, open(f"{B}/{NEW}/candidates.jsonl"))}
rec = [x for k, x in v3.items() if k not in v2]; lost = [x for k, x in v2.items() if k not in v3]
chg = [(v2[k]["pid"], x["pid"], x["class"]) for k, x in v3.items() if k in v2 and (v2[k]["pid"], v2[k]["class"]) != (x["pid"], x["class"])]
# LV dedupe as staged
lvmgo = {json.loads(l)["permit_number"].strip() for l in open(f"{H}/bexar-in/next/mgo-leonvalley/sfx/links.jsonl")}
lvmgo |= {x["permit_number"].split(":", 2)[2] for x in v3.values() if x["src"] == "mgo-leonvalley"}
rec = [x for x in rec if not (x["src"] == "lv-report-2021-2024" and x["permit_number"] in lvmgo)]
v2net = set(open(f"{BASE}").read().split())
recnet = {x["pid"] for x in rec if x["first_net"]} - v2net
by = collections.defaultdict(lambda: collections.Counter())
for x in rec: by[x["class"]]["links"] += 1
for c in ("a", "3b"):
    by[c]["properties"] = len({x["pid"] for x in rec if x["class"] == c}); by[c]["net_first_new"] = len({x["pid"] for x in rec if x["class"] == c and x["first_net"]} - v2net)
print("recovered links", len(rec), "by class", {k: dict(v) for k, v in by.items()}, "recovered net first (beyond the 116)", len(recnet),
      "by src", dict(collections.Counter(s for s, p in {(x["src"], x["pid"]) for x in rec if x["pid"] in recnet})))
print("v2 links lost", len(lost), collections.Counter(x["src"] for x in lost), "changed", len(chg))
cp = pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text", "property_usage_type", "property_type"]).to_pydict()
L = {str(p): (l, u, t) for p, l, u, t in zip(*cp.values())}
r = random.Random(20261203)
fp = [x for x in rec if x["pid"] in recnet]; ot = [x for x in rec if x["pid"] not in recnet]
# one link per property first so the sample spans properties
def spread(xs):
    seen, a, b = set(), [], []
    r.shuffle(xs)
    for x in xs: (b if x["pid"] in seen else a).append(x); seen.add(x["pid"])
    return a + b
fp, ot = spread(fp), spread(ot)
pick = (fp[:max(15, 30 - len(ot))] + ot)[:30] if len(rec) > 30 else rec
with open(f"{B}/{NEW}/handcheck-recovered.jsonl", "w") as f:
    for i, x in enumerate(pick, 1):
        l, u, t = L[x["pid"]]
        f.write(json.dumps(x | {"legal": l, "usage": u, "type": t}) + "\n")
        print(i, x["class"], x["src"], x["permit_number"], "|", x["address"], x["zips"], "->", x["pid"], x["situs"], "|", u, t, "| first", x["pid"] in recnet, "|", (l or "")[:120])
json.dump({"recovered_links": len(rec), "recovered_net_first": sorted(recnet, key=int), "lost_v2": len(lost)}, open(f"{B}/{NEW}/recovered.json", "w"), indent=1)
open(f"{B}/{NEW}/recovered_net_first.txt", "w").write("\n".join(sorted(recnet, key=int)) + "\n")
