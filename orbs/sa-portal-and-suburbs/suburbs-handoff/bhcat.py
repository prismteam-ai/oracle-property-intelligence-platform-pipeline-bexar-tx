# BH first-permit link rows + permit category from packet extraction.
import sys, re, pandas as pd
d = pd.read_csv(sys.argv[1], dtype=str).fillna("")
d = d[(d.link == "linked") & (d.prop_in_199 != "True")]
NONCON = r"PAVILION|SPECIAL EVENT|VENDOR|EXHIBITOR|PEDDLER|SOLICIT|GARAGE SALE|TEMPORARY|ALARM|FOOD|ALCOHOL|BANNER|PARADE|FIESTA"
d["vendor"] = d.permit_number.str.contains("-").map({True: "cloudpermit", False: "iworq"})
d["non_construction_hint"] = (d.category + " " + d.work_type + " " + d.work_target).str.upper().str.contains(NONCON)
out = d.rename(columns={"permit_number": "ap_number", "prop_ids": "bcad_prop_id"})[
    ["ap_number", "bcad_prop_id", "category", "work_type", "work_target", "submitted", "issued", "cost", "address", "vendor", "non_construction_hint", "source_file", "page"]]
out.insert(2, "rule", "address_situs:balcones-heights")
out.to_csv(sys.argv[2], index=False)
print(len(out), out.bcad_prop_id.nunique(), "blank category", int((out.category == "").sum()))
print(out.category.value_counts().to_dict())
k = out[~out.non_construction_hint]
print("construction-hint rows", len(k), "props", k.bcad_prop_id.nunique())
