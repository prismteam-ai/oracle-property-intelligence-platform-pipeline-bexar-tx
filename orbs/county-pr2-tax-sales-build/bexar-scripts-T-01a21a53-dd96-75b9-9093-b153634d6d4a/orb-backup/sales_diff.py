"""Published Bexar County (archive baguqeeraqkox...) vs #197: which properties lose sales and why."""
import duckdb, json
c = duckdb.connect()
P = '/home/user/levers/pub188'
D = '/home/user/bexar-data/converted/_work/publish/county/pr2b/tables-merged'
c.sql(f"""create table pub as select p.parcel_identifier pid, count(sh.cid) n,
  count(sh.ownership_transfer_date) dated, min(sh.ownership_transfer_date) first, max(sh.ownership_transfer_date) last,
  any_value(json_extract_string(sh.source_http_request,'$.url')) url, list(distinct sh.sale_type) types
  from '{P}/prop.parquet' p join '{P}/phsh.parquet' h on h.property_cid=p.property_cid
  join '{P}/sh.parquet' sh on sh.cid=h.to_cid group by 1""")
c.sql(f"""create table new as select p.parcel_identifier pid, count(*) n from '{D}/property/*.parquet' p
  join '{D}/property_has_sales_history/*.parquet' h on h.property_cid=p.property_cid group by 1""")
c.sql(f"create table newall as select parcel_identifier pid from '{D}/property/*.parquet'")
q = lambda s: c.sql(s).fetchall()
out = {
 'pub_with_sale': q("select count(*) from pub"),
 'new_with_sale': q("select count(*) from new"),
 'lost (pub has sale, #197 has none)': q("select count(*) from pub where pid not in (select pid from new)"),
 'lost_and_not_in_197_at_all': q("select count(*) from pub where pid not in (select pid from newall)"),
 'gained (#197 sale, pub none)': q("select count(*) from new where pid not in (select pid from pub)"),
 'lost_by_url': q("select url, count(*) from pub where pid not in (select pid from new) group by 1 order by 2 desc limit 5"),
 'lost_dated': q("select (dated>0) d, count(*) from pub where pid not in (select pid from new) group by 1"),
 'lost_by_types': q("select types::varchar, count(*) from pub where pid not in (select pid from new) group by 1 order by 2 desc limit 8"),
 'lost_first_year': q("select left(first,4) y, count(*) from pub where pid not in (select pid from new) group by 1 order by 2 desc limit 10"),
 'lost_sample': q("select pid, n, dated, first, last, types::varchar from pub where pid not in (select pid from new) limit 8"),
 'pub_urls_all': q("select url, count(*) from pub group by 1 order by 2 desc limit 5"),
}
c.sql("copy (select * from pub where pid not in (select pid from new)) to '/home/user/levers/nosales/lost-sales.csv'")
print(json.dumps(out, indent=1, default=str))
