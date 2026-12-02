import json, re, sys, os, collections, pyarrow.parquet as pq
H = os.path.expanduser("~"); N = 752257
SUF = r'\b(DR|DRIVE|RD|ROAD|ST|STREET|AVE|AVENUE|BLVD|LN|LANE|PL|PLACE|CT|CIR|WAY|TER|PKWY|PARK)\b'
def key(a):
    a = a.upper().replace('.', ' ')
    a = re.sub(r'\s(UNIT|APT|STE|SUITE|BLDG|#)\s*\S*.*$', '', a); a = re.sub(r'#\S*', '', a)
    a = re.sub(SUF, '', a); a = re.sub(r'\b(EAST|WEST)\b', lambda m: m[0][0], a)
    return ' '.join(a.split())
idx = collections.defaultdict(set)
for l in open(f"{H}/bexar-data/atlas/county4/situs.tsv"):
    s, z, pid, _ = l.rstrip('\n').split('\t')
    if z in ('78212', '78209'): idx[key(s)].add(pid)
grp = set(pq.read_table(f"{H}/bexar-data/converted4/publish/pi-pr3/tables/parcel/part-00000.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
rows = [json.loads(l) for l in open(sys.argv[1])]
perm = {}
for r in rows: perm.setdefault(r['permit_number'], r['address'])
st = collections.Counter(); props = set(); unm = collections.Counter()
for n, a in perm.items():
    p = idx.get(key(a), set())
    if len(p) == 1: st['unique'] += 1; props |= p
    elif p: st['multi'] += 1; props |= p if False else set()
    else: st['nomatch'] += 1; unm[a] += 1
print("permits", len(perm), dict(st))
print("matched properties", len(props), "already in #199 group", len(props & grp), "FIRST-PERMIT", len(props - grp), f"(+{len(props-grp)/N*100:.3f} points)")
print("unmatched sample", list(unm)[:15])
json.dump(sorted(props - grp), open(sys.argv[2], 'w'))
