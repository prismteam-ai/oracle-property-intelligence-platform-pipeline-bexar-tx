# Per link basis: agreement of the legacy export's Parcel column with the linked BCAD account.
import json, os, zipfile, collections, random
W = os.path.expanduser("~/bexar-work/new")
parcel = {}
for f in os.listdir(f"{W}/prepared"):
    with zipfile.ZipFile(f"{W}/prepared/{f}") as z:
        for r in json.loads(z.read("captures/permits.json"))["rows"]:
            p = str(r.get("Parcel") or "").strip()
            if p: parcel[str(r["A/P #"]).strip()] = p
by = collections.defaultdict(list)
for l in open(f"{W}/links.jsonl"):
    d = json.loads(l)
    if d["permit_number"] in parcel: by[d["basis"]].append(d)
tot = collections.Counter(json.loads(l)["basis"] for l in open(f"{W}/links.jsonl"))
random.seed(20261127)
out = {}
for b, L in sorted(by.items()):
    s = random.sample(L, min(300, len(L)))
    ok = sum(parcel[d["permit_number"]].lstrip("0") == d["pid"].lstrip("0") for d in s)
    allok = sum(parcel[d["permit_number"]].lstrip("0") == d["pid"].lstrip("0") for d in L)
    out[b] = {"links": tot[b], "with_parcel": len(L), "sample": len(s), "agree": ok, "rate": round(ok / len(s), 4),
              "all_with_parcel_rate": round(allok / len(L), 4)}
    out[b]["disagree_examples"] = [(d["permit_number"], d["key"], d["zip"], d["pid"], parcel[d["permit_number"]]) for d in s if parcel[d["permit_number"]].lstrip("0") != d["pid"].lstrip("0")][:6]
print(json.dumps(out, indent=1))
