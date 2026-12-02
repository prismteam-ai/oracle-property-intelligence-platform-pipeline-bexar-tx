"""Breakdowns of #197 no-sales properties from the tables, deed index check and probe receipts."""
import json, collections, glob, zipfile, os
import duckdb
c = duckdb.connect()
N = "'/home/user/levers/nosales/nosales.parquet'"
dc = json.load(open('/home/user/levers/nosales/deeds-check.json'))
c.sql(f"create table n as select * from {N}")
c.sql("create table wd as select unnest(?::varchar[]) pid", params=[dc['with_deeds']])
q = lambda s: c.sql(s).fetchall()
out = {}
out['by_tax_status'] = q("""select case when mv is null then 'no tax row' when tv=0 then 'fully exempt (taxable 0)'
  when tv<mv then 'partial exemption' else 'no exemption' end s, count(*) from n group by 1 order by 2 desc""")
out['usage_x_status'] = q("""select property_usage_type, sum((tv=0)::int) fully_exempt, sum((tv>0 and tv<mv)::int) partial,
  sum((tv>0 and tv>=mv)::int) none_, count(*) from n group by 1 order by 5 desc""")
out['type'] = q("select coalesce(bcad_type,'probe/not on account list'), property_type, count(*) from n group by 1,2 order by 3 desc")
out['new_account_legal'] = q(r"""select count(*) from n where regexp_matches(upper(legal), '(20(1[0-9]|2[0-6]))[- ]*(NEW|NW)\b|NEW (ACCT|ACCOUNT|PER PLAT|PLAT)')""")
out['church_usage'] = q("select count(*) from n where property_usage_type='Church'")
out['utility_usage'] = q("select count(*) from n where property_usage_type='Utility'")
out['mobile_home'] = q("select count(*) from n where bcad_type like 'MH%' or property_type='MobileHome'")
out['vacant'] = q("select count(*) from n where build_status='VacantLand'")
# probe accounts (not on the account list): receipts
rec = collections.Counter()
probe_ids = set(r[0] for r in q("select pid from n where bcad_type is null"))
for l in open('/home/user/incoming/bcad-missing/x/receipts.jsonl'):
    r = json.loads(l)
    if r.get('request_identifier') in probe_ids:
        rec[str(r.get('status'))] += 1
out['probe_receipts_status'] = rec.most_common()
out['probe_in_no_sales'] = len(probe_ids)
# probe captures: do they carry any deeds?
pd = collections.Counter()
for z in glob.glob('/home/user/incoming/bcad-missing/x/captures/*/*.zip') + glob.glob('/home/user/bexar-data/bcad/captures/*/*.zip'):
    pid = os.path.basename(z)[:-4]
    if pid not in probe_ids:
        continue
    zz = zipfile.ZipFile(z)
    names = zz.namelist()
    d = json.loads(zz.read(f'{pid}.json')) if f'{pid}.json' in names else {}
    deeds = ((d.get('deeds') or {}).get('response')) or []
    pd['has_deed_call' if 'deeds' in d else 'no_deed_call'] += 1
    pd['deeds>0' if deeds else 'deeds=0'] += 1
out['probe_capture_deeds'] = pd
print(json.dumps(out, indent=1, default=str))
json.dump(out, open('/home/user/levers/nosales/breakdown.json', 'w'), indent=1, default=str)
