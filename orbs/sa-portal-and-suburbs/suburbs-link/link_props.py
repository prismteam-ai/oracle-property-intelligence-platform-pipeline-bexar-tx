# Link permit addresses to BCAD property IDs via the County group's situs, then check each
# property ID against #199's property table (every #199 property has >= 1 permit).
# usage: venv-pq/bin/python -I link_props.py <permits.csv> <situs.parquet> <prop199.parquet> <pi199.parquet> <zips,comma> <out_prefix>
import sys, re, json, duckdb, pandas as pd
csv, situs, p199, pi199, zips, out = sys.argv[1:7]
SUF = {"DRIVE": "DR", "DR": "DR", "STREET": "ST", "ST": "ST", "ROAD": "RD", "RD": "RD", "AVENUE": "AVE", "AVE": "AVE",
       "LANE": "LN", "LN": "LN", "BOULEVARD": "BLVD", "BLVD": "BLVD", "COURT": "CT", "CT": "CT", "CIRCLE": "CIR", "CIR": "CIR",
       "PLACE": "PL", "PL": "PL", "WAY": "WAY", "PARKWAY": "PKWY", "PKWY": "PKWY", "TRAIL": "TRL", "TRL": "TRL", "LOOP": "LOOP"}
CITY = r"(SAN ANTONIO|SANANTONIO|CHINA GROVE|BALCONES H[EI]*GHTS|BALCONIES HEIGHTS|BALCONES HTS)"
def norm(a):
    a = (a or "").upper().replace(".", " ")
    a = re.sub(r"\bPREVIOUS\b", " ", a)
    a = re.sub(r"\b\d{5}(-\d{4})?\s*$", "", a.strip())
    a = re.sub(r"[ ,]+(TX|TEXAS)\s*,?\s*$", "", a.strip())
    a = re.sub(r",\s*" + CITY + r"\s*,?\s*$", "", a.strip())
    a = re.sub(r"(\b(RD|ROAD|DR|DRIVE|ST|LN|LANE|AVE|BLVD|PL|CT|CIR))\s+" + CITY + r"\s*$", r"\1", a.strip())
    a = a.replace(",", " ")
    a = re.sub(r"\b(STE|SUITE|UNIT|BLD|BLDG|APT|SP|SPC|SPACE)\s*\S+", " ", a)
    a = re.sub(r"#\s*\S+", " ", a).replace("HIGHWAY", "HWY")
    a = re.sub(r"\b(W|WEST)?\s*(IH|I|INTERSTATE)\s*-?\s*10\b(\s*(W|WEST)\b)?", " W IH 10 ", a)
    a = re.sub(r"\bFRED[A-Z]*\s*BURG[A-Z]*\b", "FREDERICKSBURG", a)
    t = a.split()
    if not t or not re.fullmatch(r"\d+[A-Z]?", t[0]): return None, None
    rest = t[1:]
    while rest and rest[-1] in SUF: rest = rest[:-1]
    return t[0], " ".join(rest)
def nodir(b): return " ".join(w for w in b.split() if w not in ("N", "S", "E", "W"))
c = duckdb.connect()
zl = ",".join(f"'{z}'" for z in zips.split(","))
s = c.sql(f"select prop_id, unnormalized_address from '{situs}' where postal_code in ({zl})").df()
s[["num", "base"]] = s["unnormalized_address"].apply(lambda a: pd.Series(norm(a)))
s = s[s["num"].notna()]
by_num = {n: g for n, g in s.groupby("num")}
have = {r[0] for r in c.sql(f"select distinct request_identifier from '{p199}'").fetchall()}
pk = pd.read_csv(csv, dtype=str).fillna("")
pub = set()
if "permit_number" in pk.columns:
    pub = {r[0] for r in c.sql(f"select distinct permit_number from '{pi199}' where source_http_request ilike '%cloudpermit%'").fetchall()}
ZIPS = set(zips.split(","))
def link(a):
    if not a.strip(): return "no_address", ""
    z = re.findall(r"\b(7\d{4})\b", a)
    if (z and z[-1] not in ZIPS) or re.search(r"HOUSTON|PFLUGERVILLE|GARDEN RIDGE|AUSTIN|DALLAS", a.upper()): return "out_of_area", ""
    n, b = norm(a)
    g = by_num.get(n)
    if g is None or not b: return "unlinked", ""
    m = g[g["base"] == b]
    if m.empty: m = g[g["base"].apply(lambda x: bool(x) and (x.startswith(b) or b.startswith(x)))]
    if m.empty: m = g[g["base"].apply(lambda x: bool(x) and bool(nodir(b)) and (nodir(x).startswith(nodir(b)) or nodir(b).startswith(nodir(x))))]
    ids = sorted(set(m["prop_id"]))
    if not ids: return "unlinked", ""
    return ("linked" if len(ids) == 1 else "ambiguous"), ";".join(ids)
pk[["link", "prop_ids"]] = pk["address"].apply(lambda a: pd.Series(link(a)))
pk["prop_in_199"] = pk["prop_ids"].apply(lambda x: any(i in have for i in x.split(";")) if x else False)
if pub: pk["permit_in_199"] = pk["permit_number"].isin(pub)
pk.to_csv(out + "_linked.csv", index=False)
lk = pk[pk["link"] == "linked"]
first = lk[~lk["prop_in_199"]]
res = {"rows": len(pk), "distinct_addresses": int(pk["address"].str.upper().str.strip().nunique()),
       "rows_linked": int((pk["link"] == "linked").sum()), "rows_ambiguous": int((pk["link"] == "ambiguous").sum()),
       "rows_unlinked": int((pk["link"] == "unlinked").sum()),
       "rows_no_address": int((pk["link"] == "no_address").sum()), "rows_out_of_area": int((pk["link"] == "out_of_area").sum()),
       "ambiguous_sites": int(pk[pk["link"] == "ambiguous"]["prop_ids"].nunique()),
       "ambiguous_sites_none_in_199": int(pk[(pk["link"] == "ambiguous") & ~pk["prop_in_199"]]["prop_ids"].nunique()),
       "linked_properties": int(lk["prop_ids"].nunique()),
       "linked_properties_already_in_199": int(lk[lk["prop_in_199"]]["prop_ids"].nunique()),
       "first_permit_properties": int(first["prop_ids"].nunique()), "first_permit_rows": len(first)}
if pub:
    res["permits_already_in_199"] = int(pk["permit_in_199"].sum())
    res["distinct_permits"] = int(pk["permit_number"].nunique())
print(json.dumps(res, indent=1))
print("unlinked:", sorted(set(pk[pk["link"] == "unlinked"]["address"])))
print("ambiguous:", pk[pk["link"] == "ambiguous"][["address", "prop_ids"]].drop_duplicates().values.tolist()[:15])
