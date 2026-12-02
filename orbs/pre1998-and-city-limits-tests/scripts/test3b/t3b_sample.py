# Deterministic sample of 20 pre-1998 SF homes with SA situs and no #202/part5 permit (run after common/build_props.py).
import duckdb
c = duckdb.connect('/home/user/bexar/bx.duckdb')
c.execute("""create or replace table s3b as select pid,yb,addr,zip,legal from props
 where city='SAN ANTONIO' and not(in202 or inp5) and property_type='SingleFamily' and yb>0 and yb<1998
 order by hash(pid||'t3b-2026-11-30') limit 20""")
for r in c.execute('select * from s3b order by yb').fetchall(): print(r)
c.execute("copy s3b to '/home/user/workspace/.amp/in/artifacts/t3b/sample20.csv'")
