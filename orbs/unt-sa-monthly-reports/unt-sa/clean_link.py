"""Clean extracted rows and link them to BCAD properties.

usage: python3 clean_link.py raw.jsonl > rows.jsonl
Input rows carry img, ark, seq, cov (YYYY-MM) besides the extract.py fields.

The reports print no zip, so linking is exact address unique countywide (SitusIndex rule
"street-unique-no-zip", raw then Pub 28 normalized), tried on a few spellings of the report's
address (trailing directional moved to the front, city suffixes the situs file uses). A row links
only when every spelling that finds anything finds the same single property.
"""
import collections, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))
from situs_link import SitusIndex  # noqa: E402
import addr_norm  # noqa: E402

DIRS = {'N', 'S', 'E', 'W', 'NE', 'NW', 'SE', 'SW'}
# report abbreviations that are not Pub 28 suffixes, and city truncations
WORD = {'BV': 'BLVD', 'HY': 'HWY', 'PY': 'PKWY', 'FREDSBG': 'FREDERICKSBURG', 'FREDBG': 'FREDERICKSBURG',
        'WURZ': 'WURZBACH', 'MALTSBRG': 'MALTSBERGER', 'ST.': 'ST'}
EXCLUDE = re.compile(r'DEMOL|WRECK|\bSIGN\b|BILLBOARD|\bMOVE\b|MOVING|TANK REMOV|FENCE ONLY|^FENCE\b|BARRICADE')


def clean_date(raw, cov):
    y, m = cov.split('-')
    g = re.search(r'(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{2})', raw)
    if g and 1 <= int(g.group(2)) <= 31:
        return f'{y}-{m}-{int(g.group(2)):02d}', 'day'
    return f'{y}-{m}', 'month'


def clean_permit(p, suffix):
    p = p.upper().strip('|.,;:\'"')
    body, last = p[:-1], p[-1:] if p else ''
    body = body.translate(str.maketrans('OQIlSGB', '0011568'))
    if last == '8' and suffix and len(p) >= 6:
        last = suffix
    return body + last


def clean_house(h):
    h = re.sub(r'^[^0-9OQ]+|[^0-9A-Z]+$', '', h.upper()).translate(str.maketrans('OQ', '00'))
    if not re.fullmatch(r'\d{1,6}[A-Z]?', h):
        return ''
    if len(h) == 5 and h[0] == '9':  # zero-padded house number read 0 -> 9 (no 9xxxx addresses in SA)
        h = '0' + h[1:]
    return h.lstrip('0') or ''


def clean_street(s):
    s = ' '.join(x for x in s.split() if not re.fullmatch(r'[a-z]{1,3}', x))
    s = re.sub(r'[#§|$*~_]', ' ', s.upper())
    s = re.sub(r'\bIH ?(10|35|37|410)([EWNS8B])\b', r'IH \1 \2', s)
    s = re.sub(r'\bIH ?10 (8|B)\b', 'IH 10 E', s)
    s = re.sub(r'\b(FM 1604) [B8]\b', r'\1 E', s)
    s = re.sub(r'\bW W WHITE\b', 'WW WHITE', s)
    s = re.sub(r'\b(AV|BV|ST|DR|RD)([NSEW])$', r'\1 \2', s)
    t = [WORD.get(x, x) for x in s.replace(',', ' ').split()]
    return ' '.join(x for x in t if re.search(r'[A-Z0-9]', x))


def spellings(house, street):
    t = street.split()
    base = [t]
    if len(t) >= 2 and t[-1] in DIRS:
        base.append([t[-1]] + t[:-1])
    out = []
    for b in base:
        k = f'{house} ' + ' '.join(b)
        out += [k, k + ' SAN ANTONIO', k + ' TX']
    return out


def classify(desc):
    d = desc.upper()
    if re.search(r'SIN(GLE)?\.? ?FAM|SFR|\bS/F\b|SINGLE FAMILY|1 ?STORY RES|2 ?STY RES|\bRES\b.*NEW|NEW RES', d):
        return 'single_family_new'
    if re.search(r'APT|UNITS|DUPLEX|MULTI', d):
        return 'multi_family'
    if re.search(r'REM|ADD|ADTN|ALTER|REPAIR|FINISH|INT\.?|FIN OUT|FINISH OUT', d):
        return 'remodel_or_addition'
    return 'building'


def suffix_index(situs_tsv):
    """bare situs key (street suffix removed) -> {normalized full key: {prop_id}} for keys that have a suffix."""
    out = collections.defaultdict(lambda: collections.defaultdict(set))
    for line in open(situs_tsv):
        k, z, pid, _ = line.rstrip('\n').split('\t')
        if addr_norm.has_suffix(k):
            out[addr_norm.bare(k)][addr_norm.norm(k)].add(pid)
    return out


def main(path):
    situs = os.path.join(HERE, 'lib', 'situs.tsv')
    idx = SitusIndex(situs, 'norm+bare')
    sfx_idx = suffix_index(situs)
    rows = [json.loads(l) for l in open(path)]
    suffix = collections.defaultdict(collections.Counter)
    for r in rows:
        if r['permit'] and r['permit'][-1].isalpha():
            suffix[r['img']][r['permit'][-1].upper()] += 1
    for r in rows:
        sfx = suffix[r['img']].most_common(1)[0][0] if suffix[r['img']] else ''
        r['permit_number'] = clean_permit(r['permit'], sfx)
        r['date_iso'], r['date_precision'] = clean_date(r['date'], r['cov'])
        r['house_number'] = clean_house(r['house'])
        u = r['unit'].split()
        if u and u[0].upper() in DIRS:  # trailing directional printed in the BLDG column
            r['street'] += ' ' + u[0].upper(); r['unit'] = ' '.join(u[1:])
        r['street_name'] = clean_street(r['street'])
        v = re.sub(r'[^\d]', '', r['valuation'])
        r['valuation_usd'] = int(v) if v else None
        r['improvement_type'] = classify(r['desc'])
        r['excluded'] = bool(EXCLUDE.search(r['desc'].upper()))
        r['bcad_prop_id'], r['link_rule'], r['link_reason'] = None, None, None
        if not (r['house_number'] and r['street_name']):
            r['link_reason'] = 'no-address'
        else:
            pids, amb = set(), False
            for k in spellings(r['house_number'], r['street_name']):
                c, basis, reason = idx.link(k, '', True)
                if reason is None:
                    pids.add((c[0], basis))
                elif reason.startswith('ambiguous'):
                    amb = True
            ids = {p for p, _ in pids}
            if amb:
                r['link_reason'] = 'ambiguous'
            elif len(ids) == 1:
                r['bcad_prop_id'] = ids.pop()
                r['link_rule'] = 'unt-address-unique-countywide:' + sorted(b for _, b in pids)[0]
            else:
                r['link_reason'] = 'conflict' if ids else 'unmatched'
            if r['link_reason'] == 'unmatched':
                # report omits the street suffix: the bare key matches exactly one suffixed situs
                # street countywide, and that street+number is exactly one property
                key = addr_norm.norm(f"{r['house_number']} {r['street_name']}")
                if not addr_norm.has_suffix(key):
                    full = sfx_idx.get(key, {})
                    if len(full) == 1:
                        (fk, p), = full.items()
                        if len(p) == 1:
                            r['bcad_prop_id'] = next(iter(p))
                            r['link_rule'] = 'unt-suffix-omitted-unique-countywide'
                            r['link_reason'] = None
                        else:
                            r['link_reason'] = 'ambiguous-suffix-omitted'
        print(json.dumps(r))


if __name__ == '__main__':
    main(sys.argv[1])
