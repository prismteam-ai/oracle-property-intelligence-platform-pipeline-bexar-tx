import sys, re, pandas as pd
d = pd.read_csv(sys.argv[1], dtype=str).fillna("")
def fix(r):
    c = r.category
    if c and not c.startswith("BALCONES"): return c, "packet_table"
    m = re.search(r"TX 782\d\d\s+(.*?)(\s+(Finished|In review|Permit issued|Issued|\d{1,2}/\d{1,2}/\d{2,4})|$)", r.packet_text)
    return (m.group(1).strip(), "packet_text_after_zip") if m and m.group(1).strip() else ("", "unknown")
d[["category", "category_source"]] = d.apply(lambda r: pd.Series(fix(r)), axis=1)
NONCON = r"PAVILION|SPECIAL EVENT|VENDOR|EXHIBITOR|PEDDLER|SOLICIT|GARAGE SALE|TEMPORARY|ALARM|FOOD|ALCOHOL|BANNER|PARADE|FIESTA|ZONING VERIFICATION|BOARD OF ADJUSTMENT|TREE TRIMMING|ABATEMENT"
d["non_construction_hint"] = (d.category + " " + d.work_type + " " + d.work_target).str.upper().str.contains(NONCON)
d.to_csv(sys.argv[2], index=False)
k = d[~d.non_construction_hint & (d.category != "")]
print("rows", len(d), "props", d.bcad_prop_id.nunique(), "unknown category", int((d.category == "").sum()),
      "| kept-if-filtered rows", len(k), "props", k.bcad_prop_id.nunique())
print(d[d.category_source != "packet_table"][["ap_number", "category"]].values.tolist())
