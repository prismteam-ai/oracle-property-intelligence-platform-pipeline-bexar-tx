# Profile: published open-data mapping by record-number prefix; BuildSA "Date" vs published dates.
import csv, glob, json, os, re, collections, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~")
R = f"{H}/bexar-in/permits3/x/stage/buildsa-raw"
t = pq.read_table(f"{H}/bexar-in/live/pi/property_improvement.parquet").to_pylist()
pub = {r["permit_number"]: r for r in t}
pre = lambda n: "-".join(n.split("-")[:2])
m = collections.defaultdict(collections.Counter)
for r in t: m[pre(r["permit_number"])][(r["improvement_type"], r["improvement_action"])] += 1
impure = {p: c.most_common(3) for p, c in m.items() if len(c) > 1}
print("prefixes", len(m), "impure", len(impure)); [print(" ", p, v) for p, v in sorted(impure.items(), key=lambda x: -sum(c for _, c in x[1]))[:15]]
seen, st, dd, typ, kinds = set(), collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
mod = collections.Counter()
for f in sorted(glob.glob(f"{R}/*.csv")):
    for r in csv.DictReader(open(f, encoding="utf-8-sig", errors="replace")):
        n = (r.get("Record Number") or "").strip()
        if not n or n in seen: continue
        seen.add(n); st["records"] += 1; mod[os.path.basename(f).split("_")[0]] += 1
        kinds[re.sub(r"\d", "9", n.split("-")[2] if n.count("-") >= 2 else n)[:6]] += 1
        if n in pub:
            p = pub[n]; st["in_pub"] += 1
            d = r["Date"]; mm, dy, y = d.split("/"); iso = f"{y}-{mm}-{dy}"
            dd["eq_app"] += iso == p["application_received_date"]; dd["eq_issue"] += iso == p["permit_issue_date"]
            typ[(r["Record Type"], p["improvement_type"], p["improvement_action"])] += 1
print(dict(st), dict(mod)); print(dict(dd)); print(kinds.most_common(15))
print("in-pub record types:"); [print(" ", k, v) for k, v in typ.most_common(30)]
