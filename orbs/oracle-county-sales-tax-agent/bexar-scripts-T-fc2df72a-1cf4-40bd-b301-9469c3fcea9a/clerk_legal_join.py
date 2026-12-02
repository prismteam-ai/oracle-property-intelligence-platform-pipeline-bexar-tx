# Offline join: raw publicsearch pages tarball -> #197 properties by full legal (NCB/CB + blk + lot, and subdivision + blk + lot).
# One-to-one: a key must belong to exactly one #197 property. Holdout: properties whose Clerk deeds are already linked by instrument.
# usage: python3 -I clerk_legal_join.py <pages.tgz> <out.json>
import sys,json,gzip,tarfile,re,collections,pickle,zlib
sys.path.insert(0,'/home/user/workspace/repo/.amp/in/orb-backup/bexar')
from legal_keys import parse,norm,lots,subnorm
K=pickle.load(open('/tmp/bx/legal_keys.pkl','rb'))
parsed,owners,subowners=K['parsed'],K['owners'],K['subowners']
import duckdb
c=duckdb.connect('/tmp/bx/bx.duckdb',read_only=True)
gap={r[0] for r in c.sql("select pid from ns").fetchall()}
# holdout: props with instrument-linked Clerk deeds -> set of docNumbers
linked=collections.defaultdict(set)
for (dn,links) in c.sql("select docNumber, cast(links as varchar) from clerk where links is not null").fetchall():
    for p in json.loads(links): linked[p].add(dn)
hold=set(sorted(p for p in linked if p in parsed)[::50])  # ~2% of linked parsed props
want=gap|hold
def uniq_key(k): return owners.get(k)
def docs(o):
    st=[o]
    while st:
        o=st.pop()
        if isinstance(o,dict):
            if 'legals' in o and 'docType' in o: yield o
            else: st.extend(o.values())
        elif isinstance(o,list): st.extend(o)
SUBRE=re.compile(r'NAME:\s*(.*?)\s+(?:LOT|BLOCK|NCB|CB|UNIT)\b')
hits=collections.defaultdict(dict); ndocs=0; pages=0; trunc=None
t=tarfile.open(sys.argv[1],'r|gz')
try:
    for m in t:
        if not m.name.endswith('.json.gz') or '/._' in m.name or 'pages/' not in m.name: continue
        pages+=1
        for d in docs(json.loads(gzip.decompress(t.extractfile(m).read()))):
            if d.get('docType')!='DEED': continue
            ndocs+=1
            for lg in d.get('legals') or []:
                if not isinstance(lg,dict): continue
                ls=lots(str(lg.get('lot') or ''))
                if not ls: continue
                blk=norm(lg.get('block')); cands=set(); via=None
                for kind,key in (('NCB','block2'),('CB','block3')):
                    if lg.get(key):
                        for l in ls:
                            o=owners.get((kind,norm(lg[key]),blk,l))
                            if o and len(o)==1: cands|=o; via='ncb'
                dn_=(lg.get('developmentName') or '').strip().upper()
                sm=re.match(r'(.+)',dn_) if dn_ else SUBRE.search((lg.get('description') or '').upper())
                if sm and not cands:
                    for l in ls:
                        o=subowners.get((subnorm(sm.group(1)),blk,l))
                        if o and len(o)==1: cands|=o; via='sub'
                for p in cands & want:
                    # cross-check subdivision when both sides have one
                    ps=parsed[p].get('sub')
                    if via=='ncb' and ps and sm and subnorm(sm.group(1)) and subnorm(sm.group(1))[:8]!=ps[:8]: continue
                    g=d.get('grantee') or []; gr=d.get('grantor') or []
                    hits[p][d.get('documentNumber')]=dict(rec=d.get('recordedDate'),inst=d.get('instrumentDate'),grantee=g[:3],grantor=gr[:3],via=via,legal=(lg.get('description') or '')[:160])
except (tarfile.ReadError,EOFError,OSError,zlib.error) as e: trunc=str(e)[:200]
H={p:v for p,v in hits.items() if p in hold}
tp=sum(1 for p,v in H.items() for dn in v if dn in linked[p]); fp_docs=sum(1 for p,v in H.items() for dn in v if dn not in linked[p])
G={p:v for p,v in hits.items() if p in gap}
res=dict(pages=pages,deeds=ndocs,truncated=trunc,holdout_props=len(hold),holdout_props_hit=len(H),holdout_docs_confirmed=tp,holdout_docs_unconfirmed=fp_docs,
         gap_props_hit=len(G),gap_by_via=collections.Counter(min(x['via'] for x in v.values()) for v in G.values()))
json.dump(dict(summary=res,gap_hits=G,holdout_hits=H,holdout_linked={p:sorted(linked[p]) for p in H}),open(sys.argv[2],'w'))
print(json.dumps(res,indent=1))
