import duckdb
c = duckdb.connect('/home/user/bexar/bx.duckdb')
A = '/home/user/bexar/atlas/'
c.execute(f"create or replace table p5 as select trim(column0) pid from read_csv('/home/user/workspace/.amp/in/orb-backup/in/part5.txt',header=false,columns={{'column0':'VARCHAR'}})")
c.execute(f"""create or replace table situs as select property_cid, first(unnormalized_address) addr, first(city_name) city,
 first(postal_code) zip, first(street_number) sn, first(street_name) st
 from '{A}c_address.parquet' where source_http_request like '%maps.bexar%' group by 1""")
c.execute(f"""create or replace table props as
select p.parcel_identifier pid, p.property_cid, pr.property_structure_built_year yb, pr.property_type, pr.property_usage_type,
 pr.property_legal_description_text legal, pr.subdivision subdiv,
 s.addr, s.city, s.zip, s.sn, s.st,
 p.parcel_identifier in (select parcel_identifier from '{A}pi_parcel.parquet') in202,
 p.parcel_identifier in (select pid from p5) inp5
from '{A}c_parcel.parquet' p left join '{A}c_property.parquet' pr on pr.property_cid=p.property_cid
left join situs s on s.property_cid=p.property_cid""")
print(c.execute("""select property_type, case when yb is null or yb=0 then 'noyb' when yb<1998 then 'pre98'
 when yb<=2020 then '98-20' else '21+' end b, count(*) from props where city='SAN ANTONIO' and not(in202 or inp5)
 and property_type='SingleFamily' group by 1,2 order by 2""").fetchall())
