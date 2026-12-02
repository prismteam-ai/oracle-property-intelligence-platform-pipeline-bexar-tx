# Memory-light address link: permit LOCATION -> BCAD prop ID via County situs (same normalizer as link_props.py).
# Then combine with point-in-parcel and check against #199.
# usage: python -I addr_link.py <kept.csv> <pip.csv> <situs.parquet> <prop199.parquet> <out_dir>
import sys, re, duckdb, pandas as pd
sys.argv_ = sys.argv
src, pipf, situs, p199, out = sys.argv[1:6]
sys.argv = [sys.argv[0]]
SUF = {"DRIVE","DR","STREET","ST","ROAD","RD","AVENUE","AVE","LANE","LN","BOULEVARD","BLVD","COURT","CT","CIRCLE","CIR","PLACE","PL","WAY","PARKWAY","PKWY","TRAIL","TRL","LOOP"}
CITY = r"(SAN ANTONIO|SANANTONIO|CHINA GROVE|BALCONES H[EI]*GHTS|[A-Z ]+)"
def norm(a):
    a = (a or "").upper().replace(".", " ")
    a = re.sub(r"\b\d{5}(-\d{4})?\s*$", "", a.strip())
    a = re.sub(r"[ ,]+(TX|TEXAS)\s*,?\s*$", "", a.strip())
    if "," in a: a = a.split(",")[0]
    else: a = re.sub(r"\s+(SAN ANTONIO|SANANTONIO|CHINA GROVE|BALCONES HEIGHTS|LEON VALLEY|CONVERSE|LIVE OAK|HELOTES|KIRBY|WINDCREST|SELMA|UNIVERSAL CITY|ALAMO HEIGHTS|CASTLE HILLS|SHAVANO PARK|TERRELL HILLS|OLMOS PARK|SCHERTZ|ELMENDORF|ADKINS|VON ORMY|ATASCOSA|SOMERSET)\s*$", "", a.strip())
    a = re.sub(r"\b(STE|SUITE|UNIT|BLD|BLDG|APT|SP|SPC|SPACE)\s*\S+", " ", a)
    a = re.sub(r"#\s*\S+", " ", a).replace("HIGHWAY", "HWY")
    a = re.sub(r"\b(W|WEST)?\s*(IH|I|INTERSTATE)\s*-?\s*10\b(\s*(W|WEST)\b)?", " W IH 10 ", a)
    t = a.split()
    if not t or not re.fullmatch(r"\d+[A-Z]?", t[0]): return None, None
    rest = t[1:]
    while rest and rest[-1] in SUF: rest = rest[:-1]
    return t[0], " ".join(rest)
idx = {}
for pid, ua in duckdb.sql(f"select prop_id, unnormalized_address from '{situs}' where unnormalized_address is not null").fetchall():
    n, b = norm(ua)
    if n and b: idx.setdefault(n, []).append((b, pid))
have = {r[0] for r in duckdb.sql(f"select distinct request_identifier from '{p199}'").fetchall()}
def link(a):
    n, b = norm(a)
    if not n or not b: return []
    g = idx.get(n, [])
    m = {p for x, p in g if x == b}
    if not m: m = {p for x, p in g if x.startswith(b) or b.startswith(x)}
    return sorted(m)
k = pd.read_csv(src, dtype=str).fillna("")
pip = pd.read_csv(pipf, dtype=str).fillna("").set_index("RECORD_ID")["pip_ids"].to_dict()
rows = []
for _, r in k.iterrows():
    A = link(r.LOCATION); P = [p for p in pip.get(r.RECORD_ID, "").split(";") if p]
    if len(A) == 1 and (not P or len(P) > 1 or P == A): pid, rule = A[0], "address_situs" + ("+point_in_parcel" if P == A else "")
    elif len(A) == 1 and len(P) == 1: pid, rule = "", "conflict_address_vs_point"
    elif len(P) == 1 and len(A) != 1: pid, rule = P[0], "point_in_parcel" + ("" if not A else "_address_ambiguous")
    else: pid, rule = "", "ambiguous" if (len(A) > 1 or len(P) > 1) else "unlinked"
    if rule == "point_in_parcel_address_ambiguous" and P[0] not in A: pid, rule = "", "conflict_address_vs_point"
    rows.append({"ap_number": r.RECORD_ID, "bcad_prop_id": pid, "rule": rule, "work": r.work, "status": r.STATUS, "location": r.LOCATION, "in_199": pid in have if pid else ""})
d = pd.DataFrame(rows)
d.to_csv(f"{out}/links_all.csv", index=False)
L = d[d.bcad_prop_id != ""]
L[["ap_number", "bcad_prop_id", "rule"]].to_csv(f"{out}/links.csv", index=False)
first = L[L.in_199 == False].drop_duplicates("bcad_prop_id")[["bcad_prop_id"]]
first.to_csv(f"{out}/first_permit_property_ids.csv", index=False)
L.drop_duplicates("bcad_prop_id")[["bcad_prop_id"]].to_csv(f"{out}/property_ids.csv", index=False)
print({"permits": len(d), "rules": d.rule.value_counts().to_dict(), "linked_permits": len(L), "linked_properties": L.bcad_prop_id.nunique(),
       "already_in_199": int(L[L.in_199 == True].bcad_prop_id.nunique()), "first_permit_properties": len(first),
       "first_by_work": L[L.in_199 == False].drop_duplicates("bcad_prop_id").work.value_counts().to_dict()})
