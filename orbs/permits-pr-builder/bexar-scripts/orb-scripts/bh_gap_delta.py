"""Balcones Heights gap delta over #249: staged run minus the sender's delivered 573, minus permit numbers #249 already
publishes from Balcones Heights, minus the BH scope cut (only CO / C of O / plan review / sign / dumpster / zoning / banner
records, as in STAGED.md) and RRIP-only rows (rental registration inspections; bh_stage's rental rule).
usage: bh_gap_delta.py <staged run.jsonl> <out.jsonl>"""
import json, re, sys, collections
import pyarrow.parquet as pq

run, out = sys.argv[1:3]
T = "/home/user/bexar-data/converted11/publish/pi-pr7/tables/property_improvement/part-00000.parquet"
SENT = "/home/user/bexar-in/next/suburbs/in/balcones_heights_permits.jsonl"
OUT = re.compile(r"(?i)certificate of|c of o|\bco\b|plan review|^review$|sign|reface|dumpster|zoning|banner|rrip")
t = pq.read_table(T, columns=["permit_number", "source_http_request"]).to_pydict()
pub = {n for n, s in zip(*t.values()) if s and ("bhtx" in s or "cloudpermit" in s)}
sent = {json.loads(l)["permit_number"]: json.loads(l)["bcad_property_id"] for l in open(SENT)}
V = [json.loads(l) for l in open(run)]
vn = {v["permit_number"]: v for v in V}
why, keep = collections.Counter(), []
lost = [n for n in sent if n not in vn]
moved = [n for n in sent if n in vn and vn[n]["bcad_property_id"] != sent[n]]
for v in V:
    n = v["permit_number"]
    if n in sent: why["sender_573"] += 1; continue
    if n in pub: why["already_in_249"] += 1; continue
    ts = [x for x in [v.get("permit_type")] + [e.get("inspection_type") for e in v["evidence"]] if x]
    if ts and all(OUT.search(x) for x in ts): why["scope_out"] += 1; continue
    if n == "3083":  # Oracle ruling 2026-12-01: keep, date null; no 2017 evidence on the record itself (checked)
        for e in v["evidence"]:
            if e.get("date") == "02/06/2016":
                e["date"] = None
                e["provenance_note"] = ("printed inspection date 2016-02-06 on the February 2017 inspection log, "
                                        "withheld as a likely typo")
    keep.append(v)
with open(out, "w") as f:
    for v in keep: f.write(json.dumps(v) + "\n")
fp = sorted({v["bcad_property_id"] for v in keep if v["first_permit_property"]})
print(dict(why), "kept", len(keep), "props", len({v["bcad_property_id"] for v in keep}), "first-permit props", len(fp), fp)
print("sender permits lost", lost, "moved", moved)
print("transcribed kept", sum(1 for v in keep if any(e.get("row_text", "").count(" | ") == 3 for e in v["evidence"])))
