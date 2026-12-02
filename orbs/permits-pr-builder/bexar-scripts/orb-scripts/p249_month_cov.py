"""Read-only: dated-month coverage per source in the #249 property_improvement table. Date = first of issue, application,
completion, close, final inspection (TDHCA/TWDB/TGRGCD/TCEQ carry only completion_date). Window = target start .. END month.
usage: p249_month_cov.py <tables dir> <out.json>"""
import collections, json, sys
import pyarrow.parquet as pq
T, OUT = sys.argv[1:3]; END = "2026-11"
F = ["permit_issue_date", "application_received_date", "completion_date", "permit_close_date", "final_inspection_date"]
SRC = {  # name: (url substring(s), window start)
    "COSA Accela/BuildSA": (["aca-prod.accela.com/COSA"], "2014-07"),
    "Converse SmartGov": (["ci-converse-tx.smartgov"], "2022-04"),
    "COSA AGOL (Demo+ROW+BSB)": (["services.arcgis.com/g1fRTDLeMgspWrYp"], "1999-05"),
    "COSA AGOL Demo_Permits": (["Demo_Permits"], "1999-05"),
    "COSA AGOL ROW_Permitting": (["ROW_Permitting"], "1999-05"),
    "SWQ": (["SWQ_Permits"], "2018-11"),
    "TCEQ PST": (["tceq.texas.gov"], "1999-10"),
    "RRC": (["mft.rrc.texas.gov"], "1977-06"),
    "Balcones Heights packets": (["bhtx.gov"], "2017-03"),
    "Balcones Heights Cloudpermit": (["cloudpermit"], "2026-05"),
    "Leon Valley reports (+Wayback)": (["leonvalleytexas.gov", "web.archive.org"], None),
    "Fair Oaks Ranch": (["fairoaksranch.gov"], None),
    "Universal City SmartGov": (["ci-universalcity"], None),
    "TDHCA": (["tdhca"], None), "TWDB": (["twdb"], None),
}
t = pq.read_table(f"{T}/property_improvement/part-00000.parquet", columns=F + ["source_http_request"]).to_pydict()
months = collections.defaultdict(collections.Counter); n = collections.Counter(); undated = collections.Counter()
for i, s in enumerate(t["source_http_request"]):
    hit = [k for k, (subs, _) in SRC.items() if any(x in s for x in subs)]
    if not hit: continue
    d = next((t[f][i] for f in F if t[f][i]), None)
    for k in hit:
        n[k] += 1
        if d: months[k][d[:7]] += 1
        else: undated[k] += 1
def rng(a, b):
    y, m = map(int, a.split("-")); out = []
    while f"{y:04d}-{m:02d}" <= b:
        out.append(f"{y:04d}-{m:02d}"); m += 1
        if m == 13: y, m = y + 1, 1
    return out
def ranges(ms):
    out, run = [], []
    for m in ms:
        if run and rng(run[-1], m)[1:2] == [m]: run.append(m)
        else:
            if run: out.append(run)
            run = [m]
    if run: out.append(run)
    return [r[0] if len(r) == 1 else f"{r[0]}..{r[-1]} ({len(r)})" for r in out]
res = {}
for k, (subs, start) in SRC.items():
    st = start or (min(months[k]) if months[k] else None)
    if not st: res[k] = {"records": n[k], "undated": undated[k]}; continue
    w = rng(st, END); have = [m for m in w if months[k][m]]; miss = [m for m in w if not months[k][m]]
    res[k] = {"records": n[k], "undated": undated[k], "window": f"{st}..{END}", "months": len(w), "covered": len(have),
              "pct": round(100 * len(have) / len(w), 1), "missing": ranges(miss), "first": min(months[k]), "last": max(months[k]),
              "before_window": sum(v for m, v in months[k].items() if m < st)}
    print(k, json.dumps({x: res[k][x] for x in ("records", "undated", "window", "covered", "months", "pct", "first", "last")}))
    print("   missing:", ", ".join(res[k]["missing"])[:1500])
json.dump({"res": res, "monthly": {k: dict(sorted(v.items())) for k, v in months.items()}}, open(OUT, "w"), indent=1)
