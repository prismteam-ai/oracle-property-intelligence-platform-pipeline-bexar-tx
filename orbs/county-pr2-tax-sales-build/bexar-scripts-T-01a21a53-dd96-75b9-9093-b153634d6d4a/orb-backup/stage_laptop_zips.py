"""Move laptop capture zips staged from the not-yet-final tar parts into ~/bexar-data/bcad/captures, but only zips whose
sha256 and size equal their latest `captured` receipt in the laptop receipts, and only for accounts the orb set does not
already hold. Appends those receipts to ~/bexar-data/bcad/receipts.jsonl (the runner discovers them from there).
Idempotent; run again as more parts arrive.
usage: stage_laptop_zips.py <staged bexar-data/bcad/captures dir> <bcad-receipts-laptop.jsonl.gz>
"""
import gzip, hashlib, json, os, sys

stage, rec_path = sys.argv[1:3]
D = os.path.expanduser("~/bexar-data/bcad")
latest = {}
with gzip.open(rec_path, "rt") as f:
    for l in f:
        r = json.loads(l)
        if r.get("status") == "captured":
            latest[str(r["request_identifier"])] = r
have = set()
with open(os.path.join(D, "receipts.jsonl")) as f:
    for l in f:
        have.add(str(json.loads(l)["request_identifier"]))
moved, bad, skipped = 0, [], 0
out = open(os.path.join(D, "receipts.jsonl"), "a")
for sh in sorted(os.listdir(stage)):
    for fn in sorted(os.listdir(os.path.join(stage, sh))):
        if not fn.endswith(".zip"):
            continue
        i = fn[:-4]
        p = os.path.join(stage, sh, fn)
        if i in have:
            skipped += 1
            continue
        r = latest.get(i)
        b = open(p, "rb").read()
        if not r or hashlib.sha256(b).hexdigest() != r.get("sha256") or len(b) != r.get("bytes"):
            bad.append(i)  # truncated tail of the stream, or a changed capture: left for the verified extraction
            continue
        os.makedirs(os.path.join(D, "captures", sh), exist_ok=True)
        os.replace(p, os.path.join(D, "captures", sh, fn))
        out.write(json.dumps(r) + "\n")
        have.add(i)
        moved += 1
out.close()
print(json.dumps({"moved": moved, "already_held": skipped, "not_matching": len(bad), "not_matching_sample": bad[:5]}))
