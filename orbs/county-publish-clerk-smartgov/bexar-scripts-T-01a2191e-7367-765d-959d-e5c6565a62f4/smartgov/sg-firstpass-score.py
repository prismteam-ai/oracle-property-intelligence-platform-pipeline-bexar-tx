"""Score the first pass against #199. usage: venv/python -I sg-firstpass-score.py <firstpass-dir> <baseline-dir>"""
import csv, html, json, re, sys, os
import duckdb

fp, base = sys.argv[1], sys.argv[2]
HOST = {"converse": "ci-converse-tx", "universal-city": "ci-universalcity-tx"}
BAD = {"Voided", "Cancelled", "Denied", "Withdrawn"}

def lines(s):
    s = re.sub(r"<script.*?</script>", "", s, flags=re.S)
    return [l.strip() for l in html.unescape(re.sub(r"<[^>]+>", "\n", s)).replace("\xa0", " ").splitlines() if l.strip()]

apps, targets = [], []
for r in csv.reader(open(os.path.join(fp, "index.csv"), newline="").read().replace("\r\n", "").replace("\r", "").splitlines()):
    if len(r) != 6:
        continue  # row still being written
    host, stratum, street, ids, guid, page = r
    t = dict(host=host, stratum=stratum, street=street, ids=ids.split(), page=page, label="", match=False)
    targets.append(t)
    if not page:
        continue
    raw = open(os.path.join(fp, page), encoding="utf-8", errors="replace").read()
    m = re.search(r'ParcelDetailMapV4Point = \{[^}]*"label":"([^"]*)"', raw)
    t["label"] = (m.group(1) if m else "").upper()
    L = lines(raw)
    if not t["label"] and "Address:" in L:
        t["label"] = L[L.index("Address:") + 1].upper()
    t["match"] = t["label"].split()[:1] == street.split()[:1]  # same house number
    for i, l in enumerate(L):
        if l.startswith("Submitted:") and i >= 3:
            issued = L[i + 1][7:].strip() if i + 1 < len(L) and L[i + 1].startswith("Issued:") else ""
            apps.append(dict(host=host, street=street, num=L[i - 3], typ=L[i - 2], st=L[i - 1],
                             sub=l[10:].strip(), issued=issued, match=t["match"]))

con = duckdb.connect()
con.execute(f"create view pi as select permit_number, property_cid, source_http_request s from '{base}/pi/property_improvement.0.parquet' where s ilike '%smartgovcommunity%'")
con.execute(f"create view cp as select property_cid, parcel_identifier from '{base}/county/parcel.0.parquet'")
for a in apps:
    row = con.execute("select string_agg(distinct cp.parcel_identifier,' ') from pi left join cp using(property_cid) where permit_number=? and s like ?",
                      [a["num"], f"%{HOST[a['host']]}%"]).fetchone()
    a["in199"] = row[0] or ""

ntargets = len(targets); nreq = sum(1 + bool(t["page"]) for t in targets)
matched = [t for t in targets if t["match"]]
gain = []
for t in matched:
    real = [a for a in apps if a["street"] == t["street"] and a["issued"] and a["st"] not in BAD]
    missing = [a for a in real if not a["in199"]]
    elsewhere = [a for a in real if a["in199"]]
    t.update(n_issued=len(real), n_missing=len(missing), n_elsewhere=len(elsewhere),
             types="; ".join(sorted({a["typ"] for a in missing})))
    if missing:
        gain.append(t)
with open(os.path.join(fp, "staged-first-permits.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(["host", "stratum", "situs", "bcad_ids", "smartgov_label", "issued_apps_missing_from_199", "types"])
    for t in gain:
        w.writerow([t["host"], t["stratum"], t["street"], " ".join(t["ids"]), t["label"], t["n_missing"], t["types"]])
with open(os.path.join(fp, "apps.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(apps[0]) if apps else ["num"]); w.writeheader(); w.writerows(apps)
props = sum(len(t["ids"]) for t in gain)
print(json.dumps(dict(targets=ntargets, requests=nreq, with_parcel=sum(bool(t["page"]) for t in targets),
    address_matched=len(matched), with_any_issued=sum(1 for t in matched if t.get("n_issued")),
    issued_all_in_199_elsewhere=sum(1 for t in matched if t.get("n_issued") and not t.get("n_missing")),
    situs_gaining=len(gain), bcad_ids_gaining=props, single_id_situs_gaining=sum(1 for t in gain if len(t["ids"]) == 1),
    per100req=round(100 * props / max(nreq, 1), 2),
    by_stratum={s: sum(len(t["ids"]) for t in gain if t["stratum"] == s) for s in ("comm", "new")}), indent=1))
for t in gain[:25]:
    print(t["host"], t["stratum"], t["street"], t["ids"][:5], t["label"], t["n_missing"], t["types"][:80])
