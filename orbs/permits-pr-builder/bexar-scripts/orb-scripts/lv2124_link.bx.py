"""Leon Valley 2021-2024 monthly PERMIT TOTALS reports -> BCAD links (held candidate).
Scope as the staged-sources leon-valley loader (+ the extra non-improvement types of these reports); link by the
sa-permits situs rules (raw -> USPS-normalized -> bare street + zip, exactly one property) in Leon Valley zips.
Holdout: rows whose number #214 already publishes from leonvalleytexas.gov -> same property?
usage: lv2124_link.py <in-dir> <out-dir>
"""
import csv, json, os, random, re, sys, collections
import pyarrow.parquet as pq
H = os.path.expanduser("~"); IN, OUT = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import situs_link  # noqa: E402
A = f"{H}/bexar-data/atlas/county5"; PI = f"{H}/bexar-data/atlas/pi214"
LV_ZIPS = {"78238", "78240", "78250"}
ISSUED = re.compile(r"ISSUED|CLOSED|COMPLETE")
OUT_OF_SCOPE = re.compile(r"SIGN|LIQUOR|PEDDLER|BULK WATER|CERTIFICATE|MAKE READY|PLATTING|IMPERVIOUS|FOOD|GARAGE|ZONING|"
                          r"REGISTRATION|ANIMAL|IMPACT FEE|SHORT TERM|VARIANCE|SPECIFIC USE|TEMPORARY|CONTRACTOR|ALARM PERMIT$|"
                          r"^\s*$|^CONSTRUCTION \(|^\(COMMERCIAL\) BUILDING -$|^\(RESIDENTIAL\) BUILDING -$")
UNIT = re.compile(r"\s+(APT|UNIT|STE|SUITE|BLDG|#)\b.*$|\s+#.*$")

def split(addr):
    a = " ".join((addr or "").upper().replace(".", " ").split())
    m = re.search(r"\b(\d{5})(?:-\d{4})?\s*$", a); z = m[1] if m else ""
    street = UNIT.sub("", a.split(",")[0]).strip()
    street = re.sub(r"\s+(LEON VALLEY|SAN ANTONIO)(\s+TX)?\s*\d{0,5}$", "", street).strip()
    return street, z

pc = pq.read_table(f"{PI}/parcel.parquet", columns=["parcel_identifier", "property_cid"]).to_pydict()
c2p = dict(zip(pc["property_cid"], pc["parcel_identifier"])); grp = set(pc["parcel_identifier"])
t = pq.read_table(f"{PI}/property_improvement.parquet", columns=["permit_number", "source_http_request", "property_cid"]).to_pydict()
lvpub = {}
for n, s, p in zip(t["permit_number"], t["source_http_request"], t["property_cid"]):
    u = (json.loads(s) if isinstance(s, str) else s)["url"]
    if n and ("leonvalleytexas" in u or "leonvalleytexas" in u.replace("%2F", "/")):
        lvpub.setdefault(str(n), set()).add(c2p[p])
cty = set(pq.read_table(f"{A}/county_parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
idx = situs_link.SitusIndex(f"{A}/situs.tsv", "norm")  # bare rule off: it strips PARK/VIEW/CREST/MEADOW (5/20 wrong)
st = collections.Counter(); hold = collections.Counter(); links, seen = [], set(); unl = []
rows = [r for r in csv.DictReader(open(f"{IN}/permits_parsed.csv")) if not r["file"].startswith("2313/")]
for r in rows:
    st["rows"] += 1
    n = r["project"].strip(); ty = " ".join(r["type"].upper().split()); s = r["status"].upper()
    if n.startswith("PZ-") or OUT_OF_SCOPE.search(ty): st["out_of_scope_type"] += 1; continue
    st["improvement_type_rows"] += 1
    if not ISSUED.search(s): st["not_issued"] += 1; continue
    if n in seen: st["duplicate_number"] += 1; continue
    seen.add(n)
    k, z = split(r["address"])
    if z not in LV_ZIPS: st["no_lv_zip"] += 1; continue
    cands, basis, why = idx.link(k, z, bool(re.match(r"\d+[A-Z]?\s+\S", k)))
    pid = cands[0] if why is None else None
    if n in lvpub:
        hold["n"] += 1
        if pid is None: hold["unlinked"] += 1
        else: hold["same" if pid in lvpub[n] else "different"] += 1
        st["number_in_214"] += 1; continue
    if pid is None:
        st[f"unlinked:{why}"] += 1
        if why == "unmatched": unl.append({"permit_number": n, "address": k, "zip": z, "type": r["type"], "status": r["status"], "source_pdf": r["file"]})
        continue
    if pid not in cty: st["no_county_record"] += 1; continue
    st["linked"] += 1
    links.append({"ap_number": n, "bcad_prop_id": pid, "rule": f"lv-report-2021-2024-situs:{basis}", "app_type": r["type"],
                  "status": r["status"], "created": r["created"], "issued": r["issued"], "source_pdf": r["file"],
                  "address": r["address"], "first_permit": pid not in grp})
props = {x["bcad_prop_id"] for x in links}; fp = sorted({x["bcad_prop_id"] for x in links if x["first_permit"]}, key=int)
with open(f"{OUT}/unlinked_unmatched.jsonl", "w") as f:
    for x in unl: f.write(json.dumps(x) + "\n")
with open(f"{OUT}/links.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(links[0])); w.writeheader(); w.writerows(links)
open(f"{OUT}/first_permit_property_ids.txt", "w").write("\n".join(fp) + "\n")
pr = hold["same"] / max(1, hold["same"] + hold["different"])
sm = {"rows": dict(st), "holdout": dict(hold), "holdout_precision": round(pr, 4), "permits": len(links), "properties": len(props),
      "first_permit_vs_214": len(fp), "issued_dates": sum(bool(x["issued"]) for x in links)}
json.dump(sm, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(sm))
for x in random.Random(188).sample([x for x in links if x["first_permit"]], min(20, len(fp))):
    print(json.dumps({k: x[k] for k in ("ap_number", "bcad_prop_id", "app_type", "address", "rule")}))
