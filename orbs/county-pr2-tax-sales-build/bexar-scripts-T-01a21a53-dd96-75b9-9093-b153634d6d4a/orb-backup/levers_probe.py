import duckdb
D = '/home/user/bexar-data/converted/_work/publish/county/pr2b/tables-merged'
c = duckdb.connect()
print(c.sql(f"select count(*), count(polygon), count(latitude), count(distinct property_cid) from '{D}/geometry/*.parquet'").fetchall())
r = c.sql(f"select latitude, longitude, left(polygon, 300), request_identifier, property_cid from '{D}/geometry/*.parquet' where polygon is not null limit 2").fetchall()
for x in r:
    print(x)
print(c.sql(f"describe select * from '{D}/properties/*.parquet'").fetchall())
