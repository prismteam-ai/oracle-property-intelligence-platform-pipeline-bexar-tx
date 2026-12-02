import json,glob,sys,collections
import duckdb
c=duckdb.connect('/tmp/bx/bx.duckdb',read_only=True)
cls=dict(c.sql("select pid,cls from nosale_c").fetchall())
rows=[]
for f in sorted(glob.glob(sys.argv[1]+'/*.json')):
    r=json.load(open(f)); d=r.get('detail') or {}
    o=d.get('Owner') or {}; v=d.get('Values') or {}
    ex=[e.get('ExemptionTypeCode') for e in d.get('Exemptions') or []]
    sc=sorted({(l.get('StateCode') or '').strip() for l in d.get('Land') or []}|{(i.get('StateCode') or '').strip() for i in d.get('Improvements') or []})
    deeds=r.get('deeds'); nd=len(deeds) if isinstance(deeds,list) else (deeds if deeds is None else 'obj')
    conf=o.get('ConfidentialFlag')
    rows.append(dict(pid=r['pid'],cls=cls.get(r['pid']),st=r['detail_status'],type=(d.get('PropertyTypeCode') or {}).get('Code'),
      owner=('CONFIDENTIAL' if conf=='T' else o.get('FullName')),conf=conf,use=(v.get('PropertyUseCode') or {}).get('Description'),
      sc=sc,ex=ex,mkt=v.get('Market'),deeds=nd,created=d.get('PropertyCreatedDate'),legal=(v.get('LegalDescription') or '')[:70],comment=(d.get('PropertyComment') or '')[:60],
      udi=len(d.get('UdiOwners') or [])))
for r in rows: print(r)
