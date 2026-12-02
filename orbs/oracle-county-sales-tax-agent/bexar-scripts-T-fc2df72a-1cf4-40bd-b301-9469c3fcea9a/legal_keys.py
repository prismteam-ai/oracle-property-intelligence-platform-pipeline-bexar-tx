# Parse BCAD legal descriptions into (kind, number, block, lot) and (subdivision, block, lot) keys; whole lots only.
import re,duckdb,collections,json,pickle
LEG=re.compile(r'^\s*(NCB|CB)\s*:?\s*(\w+(?:-\d+)?)\s*(?:\(([^)]*)\)?)?\s*,?\s*(?:BLK|BLOCK)\s*:?\s*(\w+)\s*,?\s*LOT\s*:?\s*([0-9A-Z]+(?:\s*(?:&|,|AND|THRU|-)\s*[0-9A-Z]+)*)\s*(.*)$')
PARTIAL=re.compile(r'\b(FT|FEET|IRR|PT|PTS|PART|TRI|EXC|EXCEPT|UND|UNDIVIDED|INT|AC\b|ACRE)')
def norm(x): x=(x or '').strip().upper().lstrip('0'); return x or '0'
def lots(s):
    out=set()
    s=re.sub(r'\s*THRU\s*','-',s)
    for p in re.split(r'[,&]|\s+AND\s+|\s+',s):
        p=p.strip(' .')
        if not p: continue
        m=re.fullmatch(r'(\d+)-(\d+)',p)
        if m:
            a,b=map(int,m.groups())
            if 0<=b-a<=50: out.update(str(i) for i in range(a,b+1))
            continue
        if re.fullmatch(r'\d+[A-Z]?',p): out.add(norm(p))
        else: return None
    return out or None
def subnorm(s):
    s=(s or '').upper()
    s=re.sub(r'\b(UNIT|UT|NO|SUBDIVISION|SUBD|THE)\b|#','',s); s=re.sub(r'\bPHASE\b','PH',s)
    s=re.sub(r'[^A-Z0-9]','',s); return s
def parse(legal):
    U=re.sub(r'\s+',' ',(legal or '').upper())
    m=LEG.match(U)
    if not m: return None
    kind,num,sub,blk,lot,rest=m.groups()
    if PARTIAL.search(lot+' '+rest[:40]): return None
    ls=lots(lot)
    if not ls: return None
    return dict(kind=kind,num=norm(num),sub=subnorm(sub) if sub else None,blk=norm(blk),lots=sorted(ls))
if __name__=='__main__':
    c=duckdb.connect('/tmp/bx/bx.duckdb',read_only=True)
    owners=collections.defaultdict(set); subowners=collections.defaultdict(set); parsed={}
    for pid,legal in c.sql("select pid, legal from p").fetchall():
        k=parse(legal)
        if not k: continue
        parsed[pid]=k
        for l in k['lots']:
            owners[(k['kind'],k['num'],k['blk'],l)].add(pid)
            if k['sub']: subowners[(k['sub'],k['blk'],l)].add(pid)
    ns={r[0] for r in c.sql("select pid from ns").fetchall()}
    cls=dict(c.sql("select pid,cls from nosale_c").fetchall())
    ok={p for p in ns if p in parsed and all(owners[(parsed[p]['kind'],parsed[p]['num'],parsed[p]['blk'],l)]=={p} for l in parsed[p]['lots'])}
    print('all parsed',len(parsed),'gap parsed',sum(1 for p in ns if p in parsed),'gap unique-key',len(ok))
    print(collections.Counter(cls[p] for p in ok))
    pickle.dump(dict(parsed=parsed,owners=dict(owners),subowners=dict(subowners),ok=ok),open('/tmp/bx/legal_keys.pkl','wb'))
