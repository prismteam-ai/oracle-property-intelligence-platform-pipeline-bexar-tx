"""Sample LV rows the linker leaves unlinked:unmatched (re-derives with the linker's own functions via exec of its top part)."""
import json, glob, collections, sys, os, re, random
X = sys.argv[1]
links = {json.loads(l)["permit_number"] for l in open(f"{X}/sfx/links.jsonl")}
rows = {}
for f in glob.glob(f"{X}/x/raw/leon-valley/*.json"):
    for r in json.load(open(f))["data"]: rows[r["projectID"]] = r
c = collections.Counter(); ex = collections.defaultdict(list)
for r in rows.values():
    if r["projectNumber"].strip() in links: continue
    a = " ".join((r["projectAddress"] or "").upper().split())
    m = re.match(r"\d+\S*\s+(.*)", a)
    st = m.group(1) if m else "(no number)"
    st = re.sub(r"\b(RD|ROAD|ST|STREET|DR|DRIVE|LN|LANE|SUITE.*|STE.*|#.*|BLDG.*)\b.*", "", st).strip(" .,")
    c[st] += 1; ex[st].append((r["projectNumber"], a, r["projectZip"], r["workType"][:20], r["projectStatus"]))
for k, v in c.most_common(25): print(v, k, ex[k][:2])
