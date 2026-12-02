"""Build BCAD situs index from Atlas County tables: (num, street_norm, zip) -> {property_cid}."""
import sys, pickle, collections
import duckdb
sys.path.insert(0, '/home/user/workspace/repo/.amp/in/orb-backup/sa')
from norm import parse_situs

A = '/home/user/sa/atlas'
rows = duckdb.sql(f"""
  select a.unnormalized_address, a.property_cid, p.parcel_identifier
  from '{A}/c_address.parquet' a join '{A}/c_property.parquet' p using (property_cid)
  where json_extract_string(a.source_http_request, '$.url') like 'https://maps.bexar.org/%'
""").fetchall()
idx = collections.defaultdict(set)
streets = collections.defaultdict(set)   # (street_norm, zip) -> numbers
pid = dict(duckdb.sql(f"select property_cid, parcel_identifier from '{A}/c_property.parquet'").fetchall())
for u, pc, bcad in rows:
    r = parse_situs(u)
    if not r:
        continue
    num, st, z = r
    idx[(num, st, z)].add(pc)
    streets[(st, z)].add(num)
permitted = set(x[0] for x in duckdb.sql(f"select distinct property_cid from '{A}/p_phpi.parquet'").fetchall())
print('situs keys', len(idx), 'street/zip', len(streets), 'properties', len(pid), 'permitted', len(permitted & set(pid)))
pickle.dump({'idx': dict(idx), 'streets': dict(streets), 'pid': pid, 'permitted': permitted},
            open('/home/user/sa/atlas/index.pkl', 'wb'))
