import json, os, zipfile, collections, glob
H=os.path.expanduser("~"); W=f"{H}/bexar-data/converted3/_work/buildsa-permits/prepared"
ty, mo, yr, st = (collections.Counter() for _ in range(4))
for f in glob.glob(f"{W}/*.zip"):
    for r in json.loads(zipfile.ZipFile(f).read("captures/permits.json"))["rows"]:
        ty[r["Record Type"]] += 1; mo[r["_source"]["file"].split("_")[0]] += 1; st[r["Status"]] += 1
        m, d, y = r["Date"].split("/"); yr[f"{y}-{m}"[:4] + ("H1" if m <= "06" else "H2")] += 1
print("modules", dict(mo)); print("by half-year", dict(sorted(yr.items()))); print("status", dict(st.most_common()))
for t, n in ty.most_common(25): print(f"{n:5} {t}")
