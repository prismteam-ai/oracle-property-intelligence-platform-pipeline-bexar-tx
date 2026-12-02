"""Replica of the Permit sources report's dated_month_coverage_pct (prismteam-ai/meet-backfill-progress-report
county-coverage/permit_sources_sql.py, origin/main) for Bexar (48029) on local property_improvement tables.
usage: permit_cov.py <permit-sources.csv> <out.json> <parquet or jsonl.gz extra-rows file>...
Extra-rows files (jsonl.gz) hold {"source_http_request": str|obj, "<date cols>": ...} rows appended to the scope;
a jsonl.gz line with "drop_key" removes one base row with that (permit_number, url) - see drops below."""
import collections, csv, datetime as dt, gzip, json, re, sys
from urllib.parse import unquote
import pyarrow.parquet as pq

END = dt.date.fromisoformat(sys.argv[4] if len(sys.argv) > 4 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", sys.argv[4]) else dt.date.today().isoformat())
DCOLS = ["permit_issue_date", "application_received_date", "completion_date", "final_inspection_date", "permit_close_date"]
TENANT_HOSTS = ("us.cloudpermit.com", "mgoconnect.org", "app.vertexplans.com", "vertexplans.com")
LO, HI, BAD = dt.date(1900, 1, 2), END + dt.timedelta(days=1), dt.date(1901, 1, 1)


def eff_date(row):
    for c in DCOLS:
        v = row.get(c)
        if v is None: continue
        s = str(v).strip()[:10]
        try: d = dt.date.fromisoformat(s)
        except ValueError: continue
        if LO <= d <= HI and d != BAD: return d
    return None


def norm_tenant(s):
    if not s: return None
    s = s.strip().lower().replace("%20", "-").replace("+", "-")
    s = re.sub(r"[\s/-]+", "-", s).strip("-")
    return s or None


def key_of(raw):
    try: req = json.loads(raw) if isinstance(raw, str) else raw
    except Exception: req = None
    url = (req or {}).get("url") if isinstance(req, dict) else None
    url = (url or "").strip()
    if not url: return "__unresolved__"
    if re.match(r"(?i)^https?://web\.archive\.org/web/[0-9]+[^/]*/", url):
        inner = re.sub(r"(?i)^https?://web\.archive\.org/web/[0-9]+[^/]*/", "", url)
        url = unquote(inner) if re.match(r"(?i)^https?%3a%2f%2f", inner) else inner
    base = url.split("#", 1)[0]; query = base.split("?", 1)[1].lower() if "?" in base else ""
    base = base.split("?", 1)[0]
    clean = re.sub(r"^[^/]*@", "", re.sub(r"(?i)^(?:https?://|//)", "", base))
    host = re.sub(r":(?:80|443)$", "", re.sub(r"^www\.", "", clean.split("/", 1)[0].lower()))
    path = re.sub(r"^/+|/+$", "", re.sub(r"/+", "/", clean.split("/", 1)[1] if "/" in clean else ""))
    seg = path.split("/")
    if not host: return "__unresolved__"
    if host in TENANT_HOSTS:
        body = req.get("body") if isinstance(req, dict) else None
        body = body if isinstance(body, str) and body else (json.dumps(body) if body is not None else raw if isinstance(raw, str) else json.dumps(raw))
        mv = json.dumps(req.get("multiValueQueryString")).lower() if isinstance(req, dict) and req.get("multiValueQueryString") is not None else ""
        cands = [(re.search(r'"(?:~:)?domain-group-id"\s*[,:]\s*"([^"]+)"', body or "") or [None, None])[1],
                 (re.search(r'"jurisdiction"\s*:\s*(?:\[\s*)?"([^"]+)"', mv) or [None, None])[1],
                 (re.search(r"(?:^|&)jurisdiction=([^&#]+)", query) or [None, None])[1],
                 (re.search(r'"organization_id"\s*:\s*(?:\[\s*)?"([^"]+)"', mv) or [None, None])[1],
                 (re.search(r'"organization_id"\s*:\s*(?:\[\s*)?([0-9]+)', mv) or [None, None])[1],
                 (re.search(r"(?:^|&)organization_id=([^&#]+)", query) or [None, None])[1]]
        t = next((x for x in map(norm_tenant, cands) if x), None)
        return f"{host}/@tenant={t}" if t else f"__unresolved_tenant__/{host}"
    if (host == "aca-prod.accela.com" or re.fullmatch(r"services[0-9]*\.arcgis\.com", host)) and seg[0]:
        return f"{host}/{seg[0].lower()}"
    if host.endswith(".viewpointcloud.com") and len(seg) > 1 and seg[1]:
        return f"{host}/{seg[0].lower()}/{seg[1].lower()}"
    return host


def ym(d): return d.year * 12 + d.month - 1
def ymstr(i): return f"{i // 12:04d}-{i % 12 + 1:02d}"


def main():
    cfg = [r for r in csv.DictReader(open(sys.argv[1])) if r["fips"] == "48029" and r["access_status"] == "active"]
    pref = [(p, r["source_key"]) for r in cfg for p in r["key_prefixes"].split("|") if p]
    agg = collections.defaultdict(lambda: [0, 0, set(), set()])  # key -> permits, dated, months, sample
    rows = collections.Counter()
    for f in [a for a in sys.argv[3:] if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a)]:
        if f.endswith(".parquet"):
            t = pq.read_table(f, columns=["source_http_request"] + DCOLS).to_pydict()
            it = (dict(zip(t.keys(), v)) for v in zip(*t.values()))
        else:
            it = map(json.loads, gzip.open(f, "rt"))
        cache = {}
        for r in it:
            raw = r["source_http_request"]; rk = raw if isinstance(raw, str) else json.dumps(raw, sort_keys=True)
            k = cache.get(rk) or cache.setdefault(rk, key_of(raw))
            sign = -1 if r.get("_drop") else 1
            a = agg[k]; a[0] += sign; d = eff_date(r); rows[f] += sign
            if d:
                a[1] += sign
                if sign > 0: a[2].add(ym(d))
                else: a[3].add(ym(d))  # months to re-check after drops (approximation flagged in output)
    # map observed keys to configured source keys (longest prefix)
    out = {}
    unconf = {}
    by_src = collections.defaultdict(lambda: [0, 0, set()])
    for k, (n, nd, ms, _) in agg.items():
        m = sorted([(len(p), s) for p, s in pref if k == p or k.startswith(p + "/")], key=lambda x: (-x[0], x[1]))
        if m:
            b = by_src[m[0][1]]; b[0] += n; b[1] += nd; b[2] |= ms
        else: unconf[k] = n
    cur_end = END.year * 12 + END.month - 2
    for r in cfg:
        s = r["source_key"]; n, nd, ms = by_src.get(s, [0, 0, set()])
        st = ym(dt.date.fromisoformat(r["target_from_date"])) if r["target_from_date"] else None
        en = min(ym(dt.date.fromisoformat(r["target_to_date"])) if r["target_to_date"] else cur_end, cur_end)
        dr = nd / n if n else None
        res = {"permits": n, "dated": nd, "dated_pct": round(100 * dr, 1) if n else None, "window": None, "pct": None, "missing": []}
        if st is not None and st <= en:
            win = set(range(st, en + 1)); cov = ms & win; miss = sorted(win - ms)
            res["window"] = f"{ymstr(st)}..{ymstr(en)} ({len(win)})"; res["covered"] = len(cov)
            if n and dr >= 0.05: res["pct"] = round(100 * len(cov) / len(win), 1)
            rng = []
            for i in miss:
                if rng and rng[-1][1] + 1 == i: rng[-1][1] = i
                else: rng.append([i, i])
            res["missing"] = [ymstr(a) if a == b else f"{ymstr(a)}..{ymstr(b)}" for a, b in rng]
        out[s] = res
    json.dump({"end": END.isoformat(), "rows": dict(rows), "sources": out, "unconfigured": dict(sorted(unconf.items(), key=lambda x: -x[1])[:15])},
              open(sys.argv[2], "w"), indent=1)
    for s, x in out.items():
        print(f"{s:38s} {x['pct']!s:>6} dated {x['dated_pct']!s:>5}% n={x['permits']:>9,} win={x['window']} miss={len(x['missing'])} {x['missing'][:6]}")
    print("unconfigured:", dict(sorted(unconf.items(), key=lambda x: -x[1])[:10]))


main()
