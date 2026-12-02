# Address-match the in-city-limits no-permit SF homes (t4j.in_cosa) against the unlinked SA legacy rows
# (sa-legacy-unlinked.csv.gz) on street number + normalized street name; reports parcel counts and writes matches.
import duckdb,re
c=duckdb.connect('/home/user/bexar/bx.duckdb')
c.execute("create or replace table ul as select * from read_csv('/home/user/workspace/.amp/in/orb-backup/in/sa-legacy-unlinked.csv.gz',all_varchar=true)")
print(c.execute("select reason,count(*) from ul group by 1").fetchall())
SUF=r'\s+(ST|AVE|DR|RD|CIR|BLVD|LN|CT|PT|WAY|PL|TRL|PKWY|LOOP|VIS|FLD|PASS|XING|RUN|CV|PATH|GLN|HL|HLS|BND|TER|RDG|SQ|CRK|PARK|VW|WALK|GRV|TRCE|HTS|MDW|MDWS|LNDG|SPGS|BLF|OAKS|CRST)$'
def nm(s):
    s=(s or '').upper().strip(); s=re.sub(r'^(N|S|E|W)\s+','',s); return re.sub(SUF,'',s).strip()
c.create_function('nm',nm,['VARCHAR'],'VARCHAR')
c.execute("""create or replace table inc as select pid,band,yb,zip,addr,legal, split_part(split_part(addr,',',1),' ',1) sn,
  nm(regexp_replace(split_part(addr,',',1),'^\\S+\\s+','')) st from t4j where in_cosa""")
c.execute("create or replace table ulk as select permit_number,reason,zip uzip,street_number usn,nm(street_name_norm) ust,street_key_raw,source_xlsx from ul where street_number is not null")
print('parcels any zip / same zip / rows:', c.execute("select count(distinct pid), count(distinct pid) filter(where uzip=zip), count(*) from inc join ulk on usn=sn and ust=st").fetchall())
print(c.execute("select i.band, count(distinct pid) from inc i join ulk on usn=sn and ust=st and (uzip=zip or uzip is null or uzip='') group by 1").fetchall())
c.execute("""copy (select i.pid,i.band,i.yb,i.zip,i.addr,u.permit_number,u.reason,u.uzip,u.street_key_raw,u.source_xlsx
  from inc i join ulk u on usn=sn and ust=st order by pid) to '/home/user/workspace/.amp/in/artifacts/t4/inside_city_vs_sa_unlinked.csv'""")
