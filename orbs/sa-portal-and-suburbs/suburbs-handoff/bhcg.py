# First-permit link rows for BH/CG: {ap_number, bcad_prop_id, rule} + property IDs.
import sys, pandas as pd
out = sys.argv[1]; rows = []
for city, f in [("balcones-heights", sys.argv[2]), ("china-grove", sys.argv[3])]:
    d = pd.read_csv(f, dtype=str).fillna("")
    d = d[(d.link == "linked") & (d.prop_in_199 != "True")]
    if "permit_number" not in d: d["permit_number"] = ""
    for _, r in d.iterrows():
        ap = r.permit_number or f"CG-{r.month}-{r.address}"
        rows.append({"ap_number": ap, "bcad_prop_id": r.prop_ids, "rule": f"address_situs:{city}", "city": city, "address": r.address, "source_file": r.source_file, "page": r.page})
df = pd.DataFrame(rows); df.to_csv(f"{out}/links.csv", index=False)
p = df.drop_duplicates("bcad_prop_id")[["bcad_prop_id", "city"]]; p.to_csv(f"{out}/property_ids.csv", index=False)
print(len(df), p.city.value_counts().to_dict())
