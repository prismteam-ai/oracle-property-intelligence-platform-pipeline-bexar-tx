"""Evaluate linking COSA Demo_Permits by the city's own PropID (DemolitionLocations layer 1) against published address links."""
import duckdb, json, sys
c = duckdb.connect()
c.execute("attach '/tmp/bexar/bx.duckdb' as bx (read_only)")
j = json.load(open('/tmp/gaps/cosa/join.json'))
c.execute("create table jj as select unnest(?::struct(APNO varchar, APDTTM varchar, ISSDTTM varchar, PropID bigint, Situs varchar)[], recursive:=true)", [j])
c.execute("""create table pub as select p.permit_number, b.pid, p.source_http_request like '%Demo_Permits%' demo
             from '/tmp/bexar/atlas/pi_pi.parquet' p join bx.props b on b.property_cid=p.property_cid""")
print('published demo/legacy rows with APNO, agreement of city PropID with published pid:')
print(c.execute("""select pub.demo, count(*), sum((jj.PropID::varchar=pub.pid)::int) agree, sum((jj.PropID is null)::int) nopid
                   from jj join pub on pub.permit_number=jj.APNO group by 1""").fetchall())
print(c.execute("""select jj.APNO, jj.PropID, jj.Situs, pub.pid, b.addr from jj join pub on pub.permit_number=jj.APNO
                   left join bx.props b on b.pid=pub.pid where jj.PropID is not null and jj.PropID::varchar<>pub.pid limit 12""").fetchall())
print('unpublished rows:', c.execute("""select count(*), sum((PropID is not null)::int),
   sum((b.pid is not null)::int) from jj left join bx.props b on b.pid=jj.PropID::varchar where APNO not in (select permit_number from pub)""").fetchall())
c.execute("create table un as select jj.*, b.pid bpid, b.addr baddr from jj left join bx.props b on b.pid=jj.PropID::varchar where not exists (select 1 from pub where pub.permit_number=jj.APNO)")
print('unpublished total, with PropID>0, PropID in current BCAD:', c.execute("select count(*), sum((PropID>0)::int), sum((bpid is not null)::int) from un").fetchall())
print(c.execute("select substr(regexp_extract(ISSDTTM,'\\d{4}'),1,4) y, count(*), sum((bpid is not null)::int) from un group by 1 order by 1").fetchall())
c.execute("copy un to '/tmp/gaps/cosa/unpublished_demo.csv' (header)")
