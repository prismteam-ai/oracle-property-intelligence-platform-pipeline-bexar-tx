# Grantee-name lever, step 1: index Clerk deed legals by normalized subdivision for the target subdivisions.
# usage: python3 -I grantee_index.py <pages.tgz> <targets.txt> <out.jsonl>
import sys, json, gzip, tarfile, re, zlib
sys.path.insert(0, '/home/user/workspace/repo/.amp/in/orb-backup/bexar')
from legal_keys import subnorm, norm
import duckdb

SUBP = re.compile(r'\(([^)]{3,})\)?')
BLK = re.compile(r'\b(?:BLOCK|BLK)\s*:?\s*([0-9A-Z]+)\b')
LOT = re.compile(r'\bLOT\s*:?\s*([0-9A-Z]+)\b')


def target_key(legal):
    """Loose parse of a BCAD legal: (subdivision, block, lot); any part may be None."""
    U = re.sub(r'\s+', ' ', (legal or '').upper())
    m = SUBP.search(U)
    sub = subnorm(m.group(1)) if m else None
    b = BLK.search(U); l = LOT.search(U)
    return sub or None, norm(b.group(1)) if b else None, norm(l.group(1)) if l else None


def lotset(s):
    out = set()
    for p in re.split(r'[,&]|\s+AND\s+|\s+', (s or '').upper()):
        p = p.strip(' .')
        m = re.fullmatch(r'(\d+)-(\d+)', p)
        if m:
            a, b = map(int, m.groups())
            if 0 <= b - a <= 200: out.update(str(i) for i in range(a, b + 1))
        elif re.fullmatch(r'\d+[A-Z]?', p): out.add(norm(p))
    return out


if __name__ == '__main__':
    tgz, targets, outp = sys.argv[1:4]
    c = duckdb.connect('/tmp/bx/bx.duckdb', read_only=True)
    tids = set(open(targets).read().split())
    subs = set()
    for pid, legal in c.sql("select pid, legal from ns").fetchall():
        if pid in tids:
            s, _, _ = target_key(legal)
            if s: subs.add(s)
    print('target subdivisions', len(subs), flush=True)

    def docs(o):
        st = [o]
        while st:
            o = st.pop()
            if isinstance(o, dict):
                if 'legals' in o and 'docType' in o: yield o
                else: st.extend(o.values())
            elif isinstance(o, list): st.extend(o)

    out = open(outp, 'w'); n = 0
    t = tarfile.open(tgz, 'r|gz')
    try:
        for m in t:
            if not m.name.endswith('.json.gz') or '/._' in m.name or 'pages/' not in m.name: continue
            for d in docs(json.loads(gzip.decompress(t.extractfile(m).read()))):
                if d.get('docType') != 'DEED': continue
                for lg in d.get('legals') or []:
                    if not isinstance(lg, dict): continue
                    dn = (lg.get('developmentName') or '').strip()
                    if not dn: continue
                    s = subnorm(dn)
                    if s not in subs: continue
                    out.write(json.dumps(dict(sub=s, blk=norm(lg.get('block')) if lg.get('block') else None,
                                              lots=sorted(lotset(str(lg.get('lot') or ''))), doc=d.get('documentNumber'),
                                              rec=d.get('recordedDate'), inst=d.get('instrumentDate'),
                                              grantee=[g for g in d.get('grantee') or [] if g],
                                              grantor=[g for g in d.get('grantor') or [] if g])) + '\n')
                    n += 1
    except (tarfile.ReadError, EOFError, OSError, zlib.error) as e:
        print('truncated', str(e)[:200])
    print('legal rows', n)
