import duckdb
c=duckdb.connect('/tmp/bx/bx.duckdb')
c.sql("create or replace table p as select parcel_identifier pid, property_cid, property_type, build_status, property_usage_type, property_legal_description_text legal, subdivision, property_structure_built_year yb, zoning from 'property.parquet'")
c.sql("""create or replace table s as select sh.property_cid, count(*) n, count(ownership_transfer_date) nd, max(ownership_transfer_date) last,
 sum(case when source_http_request like '%publicsearch%' then 1 else 0 end) nclerk from 'sales_history.parquet' sh group by 1""")
print(c.sql("select count(*), count(s.property_cid), sum(case when nd>0 then 1 else 0 end) from p left join s using(property_cid)").fetchall())
c.sql("create or replace table nosale as select p.* from p left join s using(property_cid) where s.property_cid is null")
print(c.sql("select property_type, build_status, count(*) from nosale group by all order by 3 desc").fetchall())
print(c.sql("select property_usage_type, count(*) from nosale group by all order by 2 desc limit 20").fetchall())
print(c.sql("select legal from nosale using sample 25 rows").fetchall())
