"""Match #197 no-sales properties to Clerk DEED rows (2000-2026 capture) by legal description:
(NCB|CB, block, lot). Read-only; writes ~/levers/nosales/clerk-match.json."""
import gzip, json, re, sys, tarfile, collections, zlib
import duckdb

TGZ = sys.argv[1]
OUT = '/home/user/levers/nosales'
rows = duckdb.sql(f"select pid, legal, property_usage_type, bcad_type, tv, mv from '{OUT}/nosales.parquet'").fetchall()
sample = {r['pid'] for r in json.load(open(f'{OUT}/sample30.json'))}
LEG = re.compile(r'^\s*(NCB|CB)\s+(\w+)\s+(?:BLK|BLOCK)\s+(\w+)\s+LOT\s+([\w\-.&, ]+?)(?:\s+\(|\s+[A-Z]{3,}|$)')


def norm(x):
    x = (x or '').strip().upper().lstrip('0')
    return x or '0'


def lots(s):
    out = set()
    for p in re.split(r'[,&]|\s+AND\s+|\s+', s or ''):
        p = p.strip(' .')
        if re.fullmatch(r'\d+', p):
            out.add(norm(p))
        elif re.fullmatch(r'\d+\.\d+', p):  # "9.10" = lots 9 and 10
            out.update(norm(q) for q in p.split('.'))
        elif re.fullmatch(r'\d+-\d+', p):
            a, b = map(int, p.split('-'))
            if 0 <= b - a <= 50:
                out.update(str(i) for i in range(a, b + 1))
    return out


# strict: whole-lot legals only ("NCB 2184 BLK 2 LOT 24", "LOT 22 & 23"), and the key must belong to
# exactly one property across all #197 properties
STRICT = re.compile(r'^\s*(NCB|CB)\s+(\w+)\s+(?:BLK|BLOCK)\s+(\w+)\s+LOT\s+(\d+(?:\s*(?:&|,|AND)\s*\d+)*)\s*(?:\(.*\))?\s*$')
D = '/home/user/bexar-data/converted/_work/publish/county/pr2b/tables-merged'
owners = collections.defaultdict(set)
for pid, legal in duckdb.sql(f"select parcel_identifier, property_legal_description_text from '{D}/property/*.parquet'").fetchall():
    m = STRICT.match((legal or '').upper())
    if not m:
        m2 = LEG.match((legal or '').upper())  # partial-lot legals still claim the lot, to keep keys unique
        if m2:
            for l in lots(re.sub(r'\b[NSEW]{1,2}\s+[\d.]+\s*FT\b', ' ', m2.group(4))):
                owners[(m2.group(1), norm(m2.group(2)), norm(m2.group(3)), l)].add(pid)
        continue
    kind, num, blk, lot = m.groups()
    for l in lots(lot):
        owners[(kind, norm(num), norm(blk), l)].add(pid)
nsids = {r[0] for r in rows}
want = collections.defaultdict(list)
parsed = 0
for pid, legal, use, bt, tv, mv in rows:
    m = STRICT.match((legal or '').upper())
    if not m:
        continue
    kind, num, blk, lot = m.groups()
    keys = [(kind, norm(num), norm(blk), l) for l in lots(lot)]
    if keys and all(owners[k] == {pid} for k in keys):
        parsed += 1
        for k in keys:
            want[k].append(pid)

hits = collections.defaultdict(list)
docs = pages = 0
truncated = None


def documents(o):
    stack = [o]
    while stack:
        o = stack.pop()
        if isinstance(o, dict):
            if 'legals' in o and 'docType' in o:
                yield o
            else:
                stack.extend(o.values())
        elif isinstance(o, list):
            stack.extend(o)


def scan(doc):
    for lg in doc.get('legals') or []:
        if not isinstance(lg, dict):
            continue
        for kind, key in (('NCB', 'block2'), ('CB', 'block3')):
            if not lg.get(key):
                continue
            for l in lots(lg.get('lot')):
                for pid in want.get((kind, norm(lg[key]), norm(lg.get('block')), l), []):
                    hits[pid].append({'doc': doc.get('documentNumber'), 'recorded': doc.get('recordedDate'),
                                      'legal': lg.get('description'), 'grantee': (doc.get('grantee') or [''])[0]})


t = tarfile.open(TGZ, 'r|gz')
try:
    for mem in t:
        if '/pages/' not in mem.name or not mem.name.endswith('.json.gz') or '/._' in mem.name:
            continue
        pages += 1
        for doc in documents(json.loads(gzip.decompress(t.extractfile(mem).read()))):
            if doc.get('docType') == 'DEED':
                docs += 1
                scan(doc)
except (tarfile.ReadError, EOFError, OSError, zlib.error) as e:
    truncated = str(e)[:200]

res = dict(pages=pages, truncated=truncated, no_sales=len(rows), legal_parsed=parsed, clerk_deeds_scanned=docs, properties_with_clerk_legal_match=len(hits),
           by_usage=collections.Counter(next(r[2] for r in rows if r[0] == p) for p in hits).most_common(),
           sample30={p: hits.get(p, [])[:3] for p in sorted(sample)},
           sample30_with_match=sum(1 for p in sample if p in hits))
json.dump({'summary': res, 'hits': hits}, open(f'{OUT}/clerk-match.json', 'w'))
print(json.dumps(res, indent=1)[:6000])
