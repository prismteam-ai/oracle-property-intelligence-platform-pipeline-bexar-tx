"""Measurement only. BCAD Parcels/MapServer/0 (pulled by bcad_parcels_pull.py) vs county7.
- BCAD PropIDs missing from county7, split new (> 1471907) vs older gaps; how many carry retired/merged legal text.
- county7 PropIDs absent from the layer (no own polygon: condo units, mobile-home/improvement-only accounts, undivided interests; NOT
  retired, Oracle 2026-12-01), plus the few whose layer legal text is merged-into/(D)/DELETED/INACTIVE/RETIRED (status in
  share/county7_not_active_in_bcad_layer.tsv). Retired = HGO 204 or such legal text only.
usage: bcad_vs_county7.py <pull dir>"""
import collections, glob, json, os, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); D = sys.argv[1]; CUT = 1471907
rows = 0; legal = collections.defaultdict(set); udi = collections.Counter(); roll = collections.Counter(); nopid = 0
for f in sorted(glob.glob(f"{D}/pages/*.json")):
    for x in json.load(open(f))["features"]:
        a = x["attributes"]; rows += 1; p = a.get("PropID")
        if not p or p <= 0: nopid += 1; continue
        p = str(int(p)); legal[p].add(str(a.get("LglDesc") or "").upper()); roll[a.get("Roll")] += 1
        if str(a.get("IS_UDI") or "").upper() in ("Y", "YES", "TRUE", "1"): udi[p] += 1
def mark(p, ls):
    for l in ls:
        if any(m != p for m in re.findall(r"\bINTO\s+(?:PID\s*#?\s*)?(\d{4,})", l)): return "merged_into"
        if re.search(rf"\b{p}\s*\(D\)|\d{{4}}\s*-?\s*DELETED\b", l): return "deleted"
        if re.search(r"\bINACTIVE\b|\bRETIRED\b", l): return "inactive_or_retired"
    return None
cp = pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text"]).to_pydict()
c7 = {str(p): str(l or "").upper() for p, l in zip(*cp.values())}
bc = set(legal)
bmark = {p: mark(p, legal[p]) for p in bc}
active = {p for p in bc if not bmark[p]}
miss = active - set(c7)
new = {p for p in miss if int(p) > CUT}; gap = miss - new
c7_absent = set(c7) - bc
c7_marked = {p for p in set(c7) & bc if bmark[p]}
c7_self_marked = {p for p in c7 if mark(p, [c7[p]])}
rep = {"bcad_layer": "https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0", "rows": rows, "rows_without_propid": nopid,
       "bcad_distinct_propids": len(bc), "bcad_marked_retired_or_merged": dict(collections.Counter(v for v in bmark.values() if v)),
       "bcad_active_propids": len(active), "county7_propids": len(c7), "max_county7_propid": max(map(int, c7)),
       "active_missing_from_county7": len(miss), "missing_new_gt_1471907": len(new), "missing_older_gaps": len(gap),
       "missing_new_range": [min(map(int, new)), max(map(int, new))] if new else None,
       "county7_absent_from_bcad_layer": len(c7_absent), "county7_present_but_bcad_marks_retired_or_merged": len(c7_marked),
       "county7_absent_from_layer_or_marked_total": len(c7_absent | c7_marked),
       "county7_own_legal_already_marks_retired": len(c7_self_marked),
       "county7_absent_or_marked_not_already_marked_in_county7": len((c7_absent | c7_marked) - c7_self_marked),
       "missing_older_gap_examples": sorted(gap, key=int)[:15], "missing_new_examples": sorted(new, key=int)[:10],
       "county7_absent_examples": sorted(c7_absent, key=int)[:15], "roll_values": dict(roll.most_common(10)), "udi_propids": len(udi)}
for n, s in (("missing_new", new), ("missing_gap", gap), ("county7_absent_from_layer", c7_absent | c7_marked)):
    open(f"{D}/{n}.txt", "w").write("\n".join(sorted(s, key=int)) + "\n")
json.dump(rep, open(f"{D}/summary.json", "w"), indent=1); print(json.dumps(rep, indent=1))
