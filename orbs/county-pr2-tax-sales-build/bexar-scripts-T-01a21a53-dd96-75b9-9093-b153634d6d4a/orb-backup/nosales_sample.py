"""Sample 30 no-sales residential/commercial properties with no exemption and check BCAD's live
deed-history endpoint, 1 worker, ~3 s apart."""
import json, time, subprocess
import duckdb
OUT = '/home/user/levers/nosales'
deeds = json.load(open(f'{OUT}/deeds-check.json'))
rows = duckdb.sql(f"""select pid, property_usage_type, property_type, mv, tv, legal from '{OUT}/nosales.parquet'
  where property_usage_type in ('Residential','Commercial') and (types is null or len(types)=0) and tv > 0
    and bcad_type is not null order by hash(pid || 'nosales-sample') limit 30""").fetchall()
res = []
for pid, use, ptype, mv, tv, legal in rows:
    url = f'https://hgo.harrisgovern.com/bexar/api/property/property-details/property-deed-history?propertyId={pid}'
    r = subprocess.run(['curl', '-s', '-m', '30', '-w', '\n%{http_code}', url], capture_output=True, text=True)
    body, code = r.stdout.rsplit('\n', 1)
    try:
        n = len(json.loads(body)) if body.strip() else 0
    except ValueError:
        n = f'unparsed:{body[:80]}'
    res.append(dict(pid=pid, use=use, type=ptype, market=mv, taxable=tv, legal=legal, bcad_live_http=code,
                    bcad_live_deeds=n, captured_at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())))
    print(json.dumps(res[-1]), flush=True)
    time.sleep(3)
json.dump(res, open(f'{OUT}/sample30.json', 'w'), indent=1)
