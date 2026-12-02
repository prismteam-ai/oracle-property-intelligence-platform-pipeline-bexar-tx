"""Relink unmatched SA legacy permits through official COSA street-name-change ordinances (Legistar).

A row links only when: its base street name equals an ordinance's old name, its permit was
issued before the ordinance date, and number + new street name + zip resolves to exactly one
BCAD property.
"""
import sys, re, csv, gzip, json, pickle, hashlib, collections
sys.path.insert(0, '/home/user/workspace/repo/.amp/in/orb-backup/sa')
from norm import norm_street, strip_suffix

LEG = '/home/user/sa/raw/legistar'
# (MatterId, old base name, new base name) taken from ordinance titles; dates come from Legistar.
PAIRS = [
    (3029, 'WALZEM', 'BRANCHING'), (3045, 'CLASSEN', 'CLASSEN'), (3393, 'TEECEE', 'PEACOCK'),
    (4093, 'CANTRELL', 'FELIX TREVINO'), (5075, 'ALTA VISTA', 'JAIME P MARTINEZ'),
    (13125, 'VAN BUREN', 'PAPE FARMS'), (23604, 'RIO GRANDE', 'MEL WAITERS'),
    (24986, 'VERANO', 'JAGUAR'), (31365, 'PEREZ', 'ROBERT B GREEN'), (32547, 'BUR', 'BURR'),
    (32547, 'BUR BLF', 'BURR BLF'), (36436, 'LOMA', 'DOMINION'), (36436, 'LOMA VW', 'DOMINION VIS'),
    (41415, 'AVIATION', 'SOUS VIDE'), (41415, 'AVIATION LNDG', 'SOUS VIDE'), (41943, 'MEDINA', 'CARLOS MARTINEZ'),
    (41421, 'LOU MELL', 'PINNACLE OAKS'),
]
matters = {}
for f in ['m1.json'] + [f'q{i}.json' for i in range(1, 20)]:
    try:
        for m in json.load(open(f'{LEG}/{f}')):
            matters[m['MatterId']] = m
    except FileNotFoundError:
        pass
# Prefer the passed/agenda date; fall back to intro date.
def mdate(m):
    return (m.get('MatterPassedDate') or m.get('MatterAgendaDate') or m.get('MatterIntroDate') or '')[:10]

D = pickle.load(open('/home/user/sa/atlas/index.pkl', 'rb'))
idx, streets, pid, permitted = D['idx'], D['streets'], D['pid'], D['permitted']
zip_streets = collections.defaultdict(list)
for (st, z) in streets:
    zip_streets[z].append(st)

DIRS = ('N', 'S', 'E', 'W')
def file_date(src):
    m = re.search(r'issued_(\d\d)_(\d\d)_(\d{4})_(\d\d)_(\d\d)_(\d{4})', src)
    return f'{m.group(6)}-{m.group(4)}-{m.group(5)}' if m else None

old_to = collections.defaultdict(list)
for mid, old, new in PAIRS:
    old_to[old].append((mid, new))

out, stats, review = [], collections.Counter(), []
for r in csv.DictReader(gzip.open('/home/user/sa/builder/sa-legacy-unlinked.csv.gz', 'rt')):
    if r['reason'] != 'unmatched':
        continue
    st = norm_street(r['street_name_norm']); z = r['zip'][:5]; num = r['street_number'].strip()
    base = strip_suffix(st)
    cand = old_to.get(base) or old_to.get(' '.join(st.split(' ')[1:]) if st.split(' ')[0] in DIRS else '')
    if not cand:
        continue
    stats['rows_on_renamed_street'] += 1
    pre = st.split(' ')[0] if st.split(' ')[0] in DIRS else None
    hits, used = set(), None
    for mid, new in cand:
        m = matters.get(mid); d = mdate(m) if m else ''
        fd = file_date(r['source_xlsx'])
        if not d or not fd or fd > d:
            stats['issued_after_ordinance'] += 1
            continue
        for s2 in zip_streets.get(z, []):
            if strip_suffix(s2) != new and s2 != new:
                continue
            if pre and s2.split(' ')[0] in DIRS and s2.split(' ')[0] != pre:
                continue
            ps = idx.get((num, s2, z))
            if ps:
                hits |= ps; used = (mid, d, s2)
    if len(hits) != 1:
        stats['no_unique_match' if not hits else 'ambiguous'] += 1
        continue
    pc = next(iter(hits)); mid, d, s2 = used
    stats['linked'] += 1
    rec = {
        'permit_number': r['permit_number'], 'source_xlsx': r['source_xlsx'],
        'legacy_street_key_raw': r['street_key_raw'], 'legacy_address': f"{num} {st} {z}",
        'relinked_address': f"{num} {s2} {z}", 'property_cid': pc, 'parcel_identifier': pid.get(pc),
        'first_permit_property': pc not in permitted,
        'link_rule': 'unique exact normalized address after official street-name change',
        'rename_evidence': {
            'legistar_matter_id': mid, 'ordinance_date': d,
            'title': matters[mid]['MatterTitle'][:300],
            'source_http_request': {'method': 'GET', 'url': f'https://webapi.legistar.com/v1/sanantonio/matters/{mid}'},
            'request_identifier': str(mid),
            'detail_url': f'https://sanantonio.legistar.com/gateway.aspx?M=F&ID={matters[mid]["MatterGuid"]}' if matters[mid].get('MatterGuid') else None,
        },
    }
    out.append(rec)
with open('/home/user/sa/stage/sa_legacy_rename_relinks.jsonl', 'w') as f:
    for rec in out:
        f.write(json.dumps(rec) + '\n')
fp = collections.Counter(rec['parcel_identifier'] for rec in out if rec['first_permit_property'])
print(dict(stats), 'linked props', len({x['property_cid'] for x in out}), 'first-permit props', len(fp))
print(collections.Counter(x['rename_evidence']['legistar_matter_id'] for x in out))
