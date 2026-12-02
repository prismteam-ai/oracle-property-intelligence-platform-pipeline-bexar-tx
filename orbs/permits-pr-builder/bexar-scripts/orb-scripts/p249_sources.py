"""Read-only: distinct permit sources in the #249 property_improvement tables (host, path/tenant key, permits, properties,
date range). Properties counted through property_has_property_improvement (a record shared by unit copies counts on each).
usage: p249_sources.py <tables dir> <out.json>"""
import collections, json, sys, urllib.parse
import pyarrow.parquet as pq
T, OUT = sys.argv[1:3]
pi = pq.read_table(f"{T}/property_improvement/part-00000.parquet",
                   columns=["cid", "source_http_request", "permit_issue_date", "application_received_date", "permit_number"]).to_pydict()
rel = pq.read_table(f"{T}/property_has_property_improvement/part-00000.parquet").to_pydict()
print("rel columns", list(rel))
fc, tc = [k for k in rel if "from" in k][0], [k for k in rel if "to" in k][0]

def tenant(req):
    for part in (req.get("json"), req.get("body"), req.get("multiValueQueryString"), req.get("query")):
        if isinstance(part, str):
            try: part = json.loads(part)
            except ValueError: part = dict(urllib.parse.parse_qsl(part))
        if not isinstance(part, dict): continue
        stack = [part]
        while stack:
            d = stack.pop()
            for k, v in d.items():
                if isinstance(v, dict): stack.append(v); continue
                if k.lower() in ("jurisdictionid", "jurisdiction", "organization_id", "organizationid", "orgid"):
                    return f"{k}={v[0] if isinstance(v, list) else v}"
    return ""

key_of, bad = {}, collections.Counter()
agg = collections.defaultdict(lambda: {"permits": 0, "min": None, "max": None, "nodate": 0, "ex_url": None, "ex_permit": None})
for cid, s, iss, app, num in zip(pi["cid"], pi["source_http_request"], pi["permit_issue_date"], pi["application_received_date"], pi["permit_number"]):
    try:
        req = json.loads(s) if s else {}
        u = urllib.parse.urlsplit(req.get("url") or "")
        host = (u.hostname or "").lower().removeprefix("www.")
    except (ValueError, AttributeError):
        req, host, u = {}, "", None
    if not host:
        bad[str(s)[:160]] += 1; key = ("<empty/unparseable>", "", "")
    else:
        seg = ""
        if host == "aca-prod.accela.com" or host.endswith(".arcgis.com"):
            seg = (u.path.strip("/").split("/") or [""])[0]
        ten = tenant(req) if any(h in host for h in ("mgoconnect.org", "cloudpermit", "vertexplans")) else ""
        key = (host, seg, ten)
    key_of[cid] = key
    a = agg[key]; a["permits"] += 1
    d = iss or app
    if d:
        a["min"] = d if a["min"] is None or d < a["min"] else a["min"]
        a["max"] = d if a["max"] is None or d > a["max"] else a["max"]
    else: a["nodate"] += 1
    if a["ex_url"] is None: a["ex_url"], a["ex_permit"] = (req.get("url") if req else s), num
props = collections.defaultdict(set); links = collections.Counter()
for f, t in zip(rel[fc], rel[tc]):
    k = key_of.get(t)
    if k is None: k = key_of.get(f); f, t = t, f
    props[k].add(f); links[k] += 1
rows = [{"host": k[0], "path_seg": k[1], "tenant": k[2], **v, "links": links[k], "properties": len(props[k])} for k, v in agg.items()]
rows.sort(key=lambda r: -r["permits"])
json.dump({"rows": rows, "bad": bad.most_common(20), "records": len(pi["cid"]), "links": len(rel[fc])}, open(OUT, "w"), indent=1)
for r in rows:
    print(f"{r['host']}|{r['path_seg']}|{r['tenant']}|{r['permits']}|{r['links']}|{r['properties']}|{r['min']}|{r['max']}|nodate {r['nodate']}|{str(r['ex_url'])[:90]}|{r['ex_permit']}")
print("bad", bad.most_common(5)); print("records", len(pi["cid"]), "links", len(rel[fc]))
