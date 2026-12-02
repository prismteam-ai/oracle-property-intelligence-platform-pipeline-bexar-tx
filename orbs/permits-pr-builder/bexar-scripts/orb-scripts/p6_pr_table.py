"""PR table for part 6: per source/rule permits, properties, first-permit (not in #214) and new (first-permit not counted by a
row above, rows ordered by first-permit). usage: p6_pr_table.py <converted dir>"""
import collections, json, os, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); C = sys.argv[1]
pub = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/pi214/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
NAMES = {"LO": "Live Oak", "AH": "Alamo Heights", "TH": "Terrell Hills", "WC": "Windcrest", "SP": "Shavano Park", "OP": "Olmos Park", "HCV": "Hill Country Village"}
rows = collections.defaultdict(lambda: [0, set()])
for line in open(f"{C}/_work/staged-6/links.jsonl"):
    r = json.loads(line); s = r["source"]
    if s == "mgo-connect":
        s = f"MGO Connect {NAMES[r['key'].split('-')[1]]}" + (" (suffix rule)" if r["rule"] == "situs_suffix_omitted_unique" else "")
    rows[s][0] += 1; rows[s][1].add(str(r["pid"]))
for f, t in (("links-part6-sa.jsonl", "SA legacy"), ("links-part6-buildsa.jsonl", "BuildSA")):
    for line in open(f"{C}/_work/{f}"):
        r = json.loads(line); s = f"{t}: {r['rule'].split(':')[0]}"
        rows[s][0] += 1; rows[s][1].add(str(r["bcad_prop_id"]))
seen = set(); out = []
for s, (n, props) in sorted(rows.items(), key=lambda kv: -len(kv[1][1] - pub)):
    fp = props - pub; new = fp - seen; seen |= fp
    out.append((s, n, len(props), len(fp), len(new)))
for x in out: print("\t".join(map(str, x)))
print("total", sum(x[1] for x in out), len(set().union(*(v[1] for v in rows.values()))), "", len(seen), sep="\t")
