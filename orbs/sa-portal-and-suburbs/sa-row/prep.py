import sys, pandas as pd
k = pd.read_csv(sys.argv[1], dtype=str).fillna("")
k["address"] = k.LOCATION
k["permit_number"] = k.RECORD_ID
k.to_csv(sys.argv[2], index=False)
