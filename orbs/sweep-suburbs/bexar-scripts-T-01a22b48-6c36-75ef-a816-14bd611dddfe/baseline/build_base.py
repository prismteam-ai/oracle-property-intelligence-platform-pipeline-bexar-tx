"""Build baseline/base.duckdb from the downloaded Atlas parquet parts:
permitted = BCAD ids with a row in #214 property_has_property_improvement;
situs = every #215 address row per BCAD id (from_cad=True for the harrisgovern CAD source, which is often a mailing address);
props = #215 property legal description / type."""
import duckdb
con = duckdb.connect('base.duckdb')
con.sql("""create or replace table permitted as select distinct p.request_identifier pid from 'p_property_0.parquet' p
  join (select distinct property_cid from 'p_phpi_0.parquet') x on x.property_cid=p.property_cid""")
con.sql("""create or replace table situs as select a.request_identifier pid, a.unnormalized_address addr, a.postal_code zip,
  a.city_name city, a.source_http_request like '%harrisgovern%' as from_cad from 'c_address_0.parquet' a""")
con.sql("""create or replace table props as select request_identifier pid, property_legal_description_text legal,
  property_type, property_usage_type from 'c_property_0.parquet'""")
print(con.sql("select (select count(*) from permitted), (select count(distinct pid) from situs)").fetchall())
