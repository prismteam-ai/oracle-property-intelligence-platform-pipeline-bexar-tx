"""Link Leon Valley report permits missing from #199 to single BCAD IDs by situs.
usage: venv/python -I lv-link.py <baseline-dir> <rows.csv> <out-dir>"""
import csv, json, os, re, sys
import duckdb

base, rows_csv, out = sys.argv[1:]
NONBUILD = re.compile(r"food|garage|short term|certificate of occupancy|impact fee|alcohol|registration|solicit|special event|home occ|tree|alarm permit|temporary|animal|zoning|specific use|plat\b|variance|pet|kennel", re.I)
OK_STATUS = re.compile(r"issued|closed|complete", re.I)
DIRS = {"N", "S", "E", "W", "NE", "NW", "SE", "SW"}
con = duckdb.connect()
pi = {r[0] for r in con.execute(f"select distinct permit_number from '{base}/pi/property_improvement.0.parquet' where source_http_request ilike '%leonvalley%'").fetchall()}
pi_ids = {r[0] for r in con.execute(f"select distinct parcel_identifier from '{base}/pi/parcel.0.parquet'").fetchall()}

def key(s):
    s = re.sub(r"^(PROJECT TYPE|ADDRESS)\s+", "", s.upper().strip())
    s = re.sub(r"^CREATED FROM \S+ TO\s+", "", s)  # page header bleeding into the first record
    s = re.split(r",| LEON VALLEY| SAN ANTONIO", s)[0]
    toks = re.sub(r"[^A-Z0-9 ]", " ", s).split()
    if len(toks) < 2 or not toks[0].isdigit():
        return None
    rest = [t for t in toks[1:] if t not in DIRS]
    return (toks[0], rest[0]) if rest else None

situs = {}
for pid, a in con.execute(f"""
 with lv as (select distinct property_cid from '{base}/county/tax_jurisdiction.0.parquet' where jurisdiction_name='CITY OF LEON VALLEY')
 select p.parcel_identifier, a.unnormalized_address from '{base}/county/parcel.0.parquet' p join lv using(property_cid)
 join '{base}/county/address.0.parquet' a using(property_cid)""").fetchall():
    if a and re.search(r"LEON VALLEY|SAN ANTONIO|782\d\d", a.upper()):
        k = key(a)
        if k:
            situs.setdefault(k, set()).add(pid)

links, unlinked = [], []
cnt = dict(report_permits=0, in199=0, missing=0, missing_nonbuilding=0, missing_not_issued=0)
for r in csv.DictReader(open(rows_csv, newline="")):
    cnt["report_permits"] += 1
    if r["permit"] in pi: cnt["in199"] += 1; continue
    cnt["missing"] += 1
    typ = r["type"].replace("Project Type", "").strip()
    if NONBUILD.search(typ): cnt["missing_nonbuilding"] += 1; continue
    if not OK_STATUS.search(r["status"]): cnt["missing_not_issued"] += 1; continue
    k = key(r["address"]); ids = situs.get(k, set()) if k else set()
    rec = dict(ap_number=r["permit"], app_type=typ, status=r["status"].strip(), created=r["created"],
               address=r["address"].replace("Address ", ""), source_pdf=os.path.basename(r["file"]))
    if len(ids) == 1:
        b = next(iter(ids))
        links.append(dict(ap_number=r["permit"], bcad_prop_id=b, rule="lv-monthly-report-situs-single-bcad",
                          first_permit=b not in pi_ids, **{k2: v for k2, v in rec.items() if k2 != "ap_number"}))
    else:
        unlinked.append(dict(rec, reason="no_situs_match" if not ids else f"multi_bcad:{len(ids)}"))
os.makedirs(out, exist_ok=True)
for name, rows in (("links.csv", links), ("unlinked.csv", unlinked)):
    with open(os.path.join(out, name), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
props = sorted({l["bcad_prop_id"] for l in links})
first = sorted({l["bcad_prop_id"] for l in links if l["first_permit"]})
open(os.path.join(out, "property_ids.txt"), "w").write("\n".join(props) + "\n")
open(os.path.join(out, "first_permit_property_ids.txt"), "w").write("\n".join(first) + "\n")
s = dict(cnt, building_issued_missing=len(links) + len(unlinked), links=len(links), unlinked=len(unlinked),
         unlinked_no_match=sum(u["reason"] == "no_situs_match" for u in unlinked),
         unlinked_multi=sum(u["reason"] != "no_situs_match" for u in unlinked),
         properties=len(props), first_permit_properties=len(first))
json.dump(s, open(os.path.join(out, "summary.json"), "w"), indent=1)
print(json.dumps(s, indent=1))
