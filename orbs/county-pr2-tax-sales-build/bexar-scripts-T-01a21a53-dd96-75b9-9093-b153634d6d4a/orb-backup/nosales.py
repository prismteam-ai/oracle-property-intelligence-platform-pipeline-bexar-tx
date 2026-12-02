"""#197 properties with no sales_history: list and breakdowns (read-only)."""
import duckdb, json
D = '/home/user/bexar-data/converted/_work/publish/county/pr2b/tables-merged'
A = '/home/user/bexar-data/bcad/account-list/accounts.csv'
OUT = '/home/user/levers/nosales'
c = duckdb.connect()
c.sql(f"""create table ns as
select p.parcel_identifier pid, p.property_cid, p.property_type, p.property_usage_type, p.build_status,
       p.property_legal_description_text legal
from '{D}/property/*.parquet' p
where p.property_cid not in (select property_cid from '{D}/property_has_sales_history/*.parquet')""")
c.sql(f"create table acct as select * from read_csv('{A}', all_varchar=true)")
c.sql(f"""create table ex as select property_cid, list(distinct exemption_type) types,
   max(tax_year) yr from '{D}/tax_exemption/*.parquet' where exemption_type is not null group by 1""")
c.sql(f"""create table tx as select property_cid, arg_max(property_market_value_amount, tax_year) mv,
   arg_max(property_taxable_value_amount, tax_year) tv, arg_max(property_exemption_amount, tax_year) exv, max(tax_year) yr
   from '{D}/tax/*.parquet' group by 1""")
c.sql("""create table nsx as select ns.*, a.property_type bcad_type, a.roll_years, a.situs, ex.types, tx.mv, tx.tv, tx.exv, tx.yr tax_year
from ns left join acct a on a.request_identifier = ns.pid left join ex using(property_cid) left join tx using(property_cid)""")
print('total properties', c.sql(f"select count(*) from '{D}/property/*.parquet'").fetchall())
print('no sales', c.sql("select count(*) from nsx").fetchall())
for q in ['bcad_type', 'property_type', 'property_usage_type', 'build_status']:
    print('==', q, c.sql(f"select {q}, count(*) n from nsx group by 1 order by n desc limit 25").fetchall())
print('== exemption types (any year)', c.sql("select t, count(*) from (select unnest(types) t from nsx) group by 1 order by 2 desc limit 40").fetchall())
print('== fully exempt (latest taxable 0, market>0)', c.sql("select count(*) from nsx where tv=0 and mv>0").fetchall())
print('== no tax rows', c.sql("select count(*) from nsx where mv is null").fetchall())
c.sql(f"copy nsx to '{OUT}/nosales.parquet'")
