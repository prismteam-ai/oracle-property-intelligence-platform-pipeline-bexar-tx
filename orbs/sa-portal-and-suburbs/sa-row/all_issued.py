import sys, pandas as pd
a = pd.read_csv(sys.argv[1], dtype=str).fillna("")
a = a[a.STATUS.isin(["Issued", "Issued with LOR", "Issued with LOV", "Closed"])].drop_duplicates("RECORD_ID")
a["work"] = "any"; a.to_csv(sys.argv[2], index=False); print(len(a))
