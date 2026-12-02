#!/usr/bin/env python3
"""Measure FCC Antenna Structure Registrations (ASR) in Bexar as property-improvement candidates.

Source: FCC ULS complete tower file r_tower.zip (RA registrations, CO coordinates, EN owners). Bexar = structure
county FIPS 48029. Kept: registrations with a date constructed. Link: structure point (NAD83) inside one BCAD parcel.
First-permit properties: linked properties not in the published property_improvement group (#202).

Usage: fcc_asr.py <r_tower_dir> <parcel_index.parquet> <bcad_names_dir> <pi_parcel.parquet> <out_dir>
"""
import collections, json, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import linkcore as LC  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

TOWER, PIDX, NAMES, PI, OUT = sys.argv[1:6]
os.makedirs(OUT, exist_ok=True)
random.seed(202)
STATUS = {"C": "Constructed", "G": "Granted", "I": "Dismantled", "T": "Terminated", "A": "Pending"}


def rows(name):
    for l in open(os.path.join(TOWER, name), encoding="latin-1"):
        yield l.rstrip("\r\n").split("|")


def mdy(s):
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s or "")
    return f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else None


def dms(d, m, s, h):
    v = float(d) + float(m) / 60 + float(s or 0) / 3600
    return -v if h in ("S", "W") else v


ra = {f[3]: f for f in rows("RA.dat") if len(f) > 32 and f[26] == "48029"}
pts = collections.defaultdict(set)
for f in rows("CO.dat"):
    if f[3] in ra and f[6] and f[11]:
        pts[f[3]].add((round(dms(f[11], f[12], f[13], f[14]), 7), round(dms(f[6], f[7], f[8], f[9]), 7)))
owner = {f[3]: f[9] for f in rows("EN.dat") if f[3] in ra and f[5] == "O"}
recs = []
for reg, f in ra.items():
    p = sorted(pts.get(reg, ()))
    recs.append({"id": f"FCC-ASR-{reg}", "registration": reg, "status": STATUS.get(f[8], f[8]), "issued": mdy(f[11]),
                 "date": mdy(f[12]), "dismantled": mdy(f[13]), "address": f[23], "city": f[24], "zip": f[27][:5],
                 "structure_type": f[32], "owner": owner.get(reg, ""), "names": [owner.get(reg, "")],
                 "coords": p[0] if len(p) == 1 else None})

xs = [r["coords"] for r in recs if r["coords"]]
geo = LC.Parcels(PIDX, (min(x for x, _ in xs) - .01, min(y for _, y in xs) - .01, max(x for x, _ in xs) + .01, max(y for _, y in xs) + .01))
names = LC.load_names(NAMES)
published = set(pq.read_table(PI, columns=["parcel_identifier"]).column(0).to_pylist())
kept = [r for r in recs if r["date"]]
st, links = collections.Counter(), []
for r in kept:
    pid, miss = geo.in_parcel(r["coords"]) if r["coords"] else (None, "several-or-no-coordinates")
    r["prop_id"], r["how"] = pid, "point-in-parcel" if pid else None
    st[r["how"] or f"unlinked:{miss}"] += 1
    if pid:
        links.append(r)
rep = LC.summarize(recs, kept, links, st, published, geo.jurisdiction, names, geo.ids)
rep["status_linked"] = dict(collections.Counter(r["status"] for r in links))
rep["structure_types_linked"] = dict(collections.Counter(r["structure_type"] for r in links).most_common(8))
rep["owners_linked_top"] = dict(collections.Counter(r["owner"] for r in links).most_common(10))
rep["structures_per_property_max"] = max(collections.Counter(r["prop_id"] for r in links).values()) if links else 0
json.dump(rep, open(os.path.join(OUT, "fcc-asr-report.json"), "w"), indent=1)
with open(os.path.join(OUT, "fcc-asr-links.jsonl"), "w") as f:
    for r in links:
        f.write(json.dumps(r) + "\n")
with open(os.path.join(OUT, "fcc-asr-review15.jsonl"), "w") as f:
    for r in random.sample(links, min(15, len(links))):
        f.write(json.dumps(dict(r, published_permit=r["prop_id"] in published, jurisdiction=geo.jurisdiction.get(r["prop_id"]))) + "\n")
print(json.dumps(rep, indent=1))
