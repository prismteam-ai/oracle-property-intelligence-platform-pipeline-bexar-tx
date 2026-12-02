"""Build UC SmartGov links {ap_number, bcad_prop_id, rule} for issued permits missing from #199,
at situs that map to a single BCAD ID. usage: venv/python -I uc-links.py <baseline-dir> <out-dir> <apps.csv> <known.csv> <gaps.txt>"""
import csv, json, os, re, sys
import duckdb

base, out, apps_csv, known_csv, gaps_txt = sys.argv[1:]
BAD = {"Voided", "Cancelled", "Denied", "Withdrawn"}
SKIP = {"2910 PAT BOOKER RD"}  # mobile-home park relocations: excluded on request
gaps = set(open(gaps_txt).read().split())
con = duckdb.connect()
uc199 = {r[0] for r in con.execute(f"select distinct permit_number from '{base}/pi/property_improvement.0.parquet' where source_http_request ilike '%ci-universalcity-tx%'").fetchall()}
pi_ids = {r[0] for r in con.execute(f"select distinct parcel_identifier from '{base}/pi/parcel.0.parquet'").fetchall()}
# situs -> BCAD IDs inside Universal City (County situs, unnormalized_address up to the city name)
rows = con.execute(f"""
 with uc as (select distinct property_cid from '{base}/county/tax_jurisdiction.0.parquet' where jurisdiction_name='CITY OF UNIVERSAL CITY')
 select p.parcel_identifier, a.unnormalized_address from '{base}/county/parcel.0.parquet' p join uc using(property_cid)
 join '{base}/county/address.0.parquet' a using(property_cid) where a.unnormalized_address ilike '%UNIVERSAL CITY%'""").fetchall()
situs = {}
for pid, a in rows:
    s = re.sub(r"\s+", " ", re.split(r",| UNIVERSAL CITY", a.upper())[0]).strip()
    situs.setdefault(s, set()).add(pid)

def norm(s):
    return re.sub(r"\s+", " ", s.upper()).strip()

apps = []
for r in csv.DictReader(open(apps_csv)):
    if r["host"] == "universal-city":
        apps.append((norm(r["street"]), r["num"], r["typ"], r["st"], r["issued"]))
for r in csv.DictReader(open(known_csv, newline="")):
    if "2280_PAT_BOOKER" in r["file"]:
        apps.append(("2280 PAT BOOKER RD", r["app_number"], r["app_type"], r["status"], r["issued"]))

links, skipped = [], {"in199": 0, "not_issued": 0, "park": 0, "multi_or_no_bcad": 0}
seen = set()
for s, num, typ, st, issued in apps:
    if (num, s) in seen:
        continue
    seen.add((num, s))
    if num in uc199: skipped["in199"] += 1; continue
    if not issued or st in BAD: skipped["not_issued"] += 1; continue
    if s in SKIP: skipped["park"] += 1; continue
    ids = situs.get(s, set())
    if len(ids) != 1: skipped["multi_or_no_bcad"] += 1; continue
    links.append(dict(ap_number=num, bcad_prop_id=next(iter(ids)), rule="smartgov-parcel-page-situs-single-bcad",
                      app_type=typ, status=st, issued=issued, situs=s, in_gap_list=num in gaps,
                      first_permit=next(iter(ids)) not in pi_ids))
os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "links.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(links[0])); w.writeheader(); w.writerows(links)
props = sorted({l["bcad_prop_id"] for l in links})
open(os.path.join(out, "property_ids.txt"), "w").write("\n".join(props) + "\n")
summary = dict(links=len(links), properties=len(props), first_permit_properties=sum(1 for p in props if p not in pi_ids),
               links_in_gap_list=sum(l["in_gap_list"] for l in links), skipped=skipped, gap_numbers_total=len(gaps))
json.dump(summary, open(os.path.join(out, "summary.json"), "w"), indent=1)
print(json.dumps(summary, indent=1))
for p in props:
    print(p, sorted({l["situs"] for l in links if l["bcad_prop_id"] == p}))
