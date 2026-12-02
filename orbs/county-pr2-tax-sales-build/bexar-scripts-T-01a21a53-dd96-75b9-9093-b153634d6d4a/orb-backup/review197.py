"""Read-only review checks on #197 tables (and PR #1 for comparison)."""
import json, duckdb
c = duckdb.connect()
D = '/home/user/bexar-data/converted/_work/publish/county/pr2b/tables-merged'
P = '/home/user/levers/pub188'
q = lambda s: c.sql(s).fetchall()
u = lambda col='source_http_request': f"json_extract_string({col},'$.url')"
o = {}
# 2. geometry and placeholders
o['geom_197'] = q(f"select count(*), count(distinct property_cid) from '{D}/parcel_has_geometry/*.parquet'")
o['geom_pr1'] = q(f"select count(*), count(distinct property_cid) from '{P}/phg.parquet'")
o['nonpositive_ids_197'] = q(f"select count(*) from '{D}/property/*.parquet' where try_cast(parcel_identifier as bigint) is null or try_cast(parcel_identifier as bigint) <= 0 or parcel_identifier in ('9999','99999')")
o['nonpositive_ids_pr1'] = q(f"select count(*) from '{P}/prop.parquet' where try_cast(parcel_identifier as bigint) is null or try_cast(parcel_identifier as bigint) <= 0")
o['gis_sales_rows_197'] = q(f"select count(*), count(ownership_transfer_date) from '{D}/sales_history/*.parquet' where {u()} like '%maps.bexar.org%'")
o['sales_by_source_197'] = q(f"select {u()} s, count(*), count(ownership_transfer_date), count(purchase_price_amount), count(sale_type) from '{D}/sales_history/*.parquet' group by 1 order by 2 desc")
# 3. price
o['price_nonnull_by_source_197'] = q(f"select {u()} s, count(*), min(purchase_price_amount), max(purchase_price_amount) from '{D}/sales_history/*.parquet' where purchase_price_amount is not null group by 1")
# 4. deed type fill
o['deed_type_fill_197'] = q(f"select {u()} s, count(*), count(deed_type), round(100.0*count(deed_type)/count(*),2) from '{D}/deed/*.parquet' group by 1 order by 2 desc")
o['deed_type_values_197'] = q(f"select deed_type, count(*) from '{D}/deed/*.parquet' group by 1 order by 2 desc limit 15")
o['sale_type_values_197'] = q(f"select sale_type, count(*) from '{D}/sales_history/*.parquet' group by 1 order by 2 desc limit 10")
# 5. tax
o['exemption_types'] = q(f"select exemption_type, count(*), count(exemption_value), sum((exemption_value>0)::int) from '{D}/tax_exemption/*.parquet' group by 1 order by 2 desc limit 20")
o['tax_years_sources'] = q(f"select tax_year, {u()} s, count(*), count(distinct source_http_request) from '{D}/tax/*.parquet' group by 1,2 order by 1,2")
o['tax_freeze_cols'] = q(f"select count(*), count(homestead_cap_loss_amount), count(property_exemption_amount), sum((property_exemption_amount>0)::int) from '{D}/tax/*.parquet'")
o['to_rows_year_in_request'] = q(f"""select count(*), sum((source_http_request like '%' || tax_year::varchar || '%')::int) from '{D}/tax/*.parquet' where tax_year between 2003 and 2020""")
o['to_sample_request'] = q(f"select tax_year, source_http_request from '{D}/tax/*.parquet' where tax_year in (2003,2020) limit 2")
print(json.dumps(o, indent=1, default=str))
