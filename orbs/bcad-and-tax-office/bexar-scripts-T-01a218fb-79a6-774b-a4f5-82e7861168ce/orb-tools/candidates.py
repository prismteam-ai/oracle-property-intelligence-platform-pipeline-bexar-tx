"""Candidate missing BCAD prop_ids: integers between the smallest and largest captured prop_id
that are not in the account list. Captured = orb zips + laptop zips (names in the laptop tar).
Usage: candidates.py <accounts.csv> <laptop-tar-names.txt> <orb-captures-dir> <out-dir>"""
import csv, os, random, re, sys, json

acc_csv, names, orb_dir, out = sys.argv[1:5]
listed = {int(r["request_identifier"]) for r in csv.DictReader(open(acc_csv, newline=""))}
cap = set()
for d in os.listdir(orb_dir):
    for f in os.listdir(f"{orb_dir}/{d}"):
        if f.endswith(".zip"):
            cap.add(int(f[:-4]))
orb_n = len(cap)
for l in open(names):
    m = re.search(r"/captures/\d{3}/(\d+)\.zip$", l.strip())
    if m:
        cap.add(int(m.group(1)))
lo, hi = min(cap), max(cap)
cand = [i for i in range(lo, hi + 1) if i not in listed]
os.makedirs(out, exist_ok=True)
open(f"{out}/candidates.txt", "w").write("".join(f"{i}\n" for i in cand))
random.seed(20261127)
sample = sorted(random.sample(cand, min(3000, len(cand))))
open(f"{out}/sample-3000.txt", "w").write("".join(f"{i}\n" for i in sample))
# where the candidates sit: per 100k band
bands = {}
for i in cand:
    bands[i // 100000 * 100000] = bands.get(i // 100000 * 100000, 0) + 1
summary = {"listed_ids": len(listed), "captured_ids": len(cap), "orb_zips": orb_n, "captured_not_listed": len(cap - listed),
           "listed_not_captured": len(listed - cap), "min_captured": lo, "max_captured": hi,
           "range_size": hi - lo + 1, "candidates": len(cand), "listed_outside_range": len([i for i in listed if i < lo or i > hi]),
           "candidates_per_100k_band": bands, "sample_seed": 20261127, "sample_size": len(sample)}
json.dump(summary, open(f"{out}/candidates-summary.json", "w"), indent=1)
print(json.dumps(summary, indent=1))
