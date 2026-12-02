import duckdb,re,json
c=duckdb.connect('/tmp/bx/bx.duckdb')
rows=c.sql(r"""select l.pid, n.legal, l.inst, k.recorded, k.instrument_date, cast(k.links as varchar) links, k.docId
 from legal_inst_any l join clerk k on k.docNumber=l.inst join ns n on n.pid=l.pid""").fetchall()
out=[]
for pid,legal,inst,rec,idt,links,docid in rows:
    U=legal.upper(); i=U.find(inst)
    ctx=U[max(0,i-60):i+11]
    # role of the cited deed relative to this account, from the words just before the number
    pre=U[max(0,i-60):i]
    seg=re.split(r'[/\\.;]{2,}|//',pre)[-1]
    if re.search(r'REMAIN|REMS\b|RMS\b|NON ADJ',seg): role='remains'
    elif re.search(r'COMBIN|MERGE',seg) and not re.search(r'SPLIT',seg): role='combine'
    elif re.search(r'SPLIT|NEW|PER DEED|PER DEEDS|CONVEY|DEED',seg): role='new_or_split_per_deed'
    else: role='other'
    out.append(dict(pid=pid,inst=inst,recorded=rec,role=role,ctx=ctx.strip(),links=links,docId=docid))
c.sql("create or replace table leverA as select * from read_json_auto(?)",params=None) if False else None
json.dump(out,open('/tmp/bx/leverA.json','w'))
import collections
print(len(out),len({o['pid'] for o in out}))
print(collections.Counter(o['role'] for o in out))
print('pids by best role',collections.Counter(min((o['role'] for o in out if o['pid']==p),key=['new_or_split_per_deed','combine','other','remains'].index) for p in {o['pid'] for o in out}))
print(collections.Counter('linked' if o['links'] not in (None,'null') else 'unlinked' for o in out))
for o in out[:12]: print(o['role'],'|',o['ctx'],'|',o['recorded'],o['links'])
