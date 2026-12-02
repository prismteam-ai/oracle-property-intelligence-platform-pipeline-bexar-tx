# China Grove packet permits vs #199: address-match to properties, count first-permit properties.
# usage: venv-pq/bin/python -I first_permit_cg.py <permits.csv> <pi.parquet> <addr.parquet>
import sys, duckdb
csv, pi, addr = sys.argv[1:4]
c = duckdb.connect()
N = r"regexp_replace(upper(trim({})), '\s+(DR|DRIVE|ST|STREET|RD|ROAD|AVE|LN|LANE|BLVD|CT|CIR|PL|WAY|PKWY|TRL|HWY)\.?(\s.*)?$', '')"
c.sql(f"create table pk as select *, {N.format('address')} k from read_csv_auto('{csv}', all_varchar=true)")
src = "split_part(unnormalized_address, ',', 1)"
c.sql(f"create table ak as select property_cid, {N.format(src)} k from '{addr}' where regexp_matches(unnormalized_address, 'TX 78263$')")
print("78263 properties in #199:", c.sql("select count(*) from ak").fetchall()[0][0])
c.sql("create table m as select pk.*, ak.property_cid from pk left join ak using (k)")
c.sql(f"create table prior as select property_cid, count(*) n from '{pi}' group by 1")
print(c.sql("""select count(*) rows, count(property_cid) matched_rows, count(distinct property_cid) props,
  count(distinct case when coalesce(prior.n,0)=0 and property_cid is not null then property_cid end) first_permit_props
  from m left join prior using (property_cid)"""))
print(c.sql("select distinct address from m where property_cid is null"))
