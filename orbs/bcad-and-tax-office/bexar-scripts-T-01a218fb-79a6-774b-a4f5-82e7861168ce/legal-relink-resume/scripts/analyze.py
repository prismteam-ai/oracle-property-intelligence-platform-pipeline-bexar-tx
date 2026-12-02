"""Score the full legal-description pull (sample + full raw files).
Rules: portal legal(s) for the permit's related parcels normalize to exactly one whole-lot
'NCB n BLK b LOT l' key; that key maps to exactly one BCAD PID; and the BCAD situs street matches the
permit street (dirs/suffixes/highway words ignored, spaces collapsed, two documented renames).
A linked address links every pool permit at that address. First permit = PID not in #202 and not in part 5.
Usage: python analyze.py --base-dir <dir> [--stage]   (--stage writes <dir>/stage/)"""
import json, gzip, re, sys, collections, math, random, os, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from legal_norm import norm as _norm
from addr import C1, C2
L = None  # <base>/data/, set in __main__


def norm(s):
    if not s: return None
    s = re.sub(r'\b(N?CB|BLK|BLOCK|LOT)\s*:', r'\1 ', s.upper())  # 'NCB: 17685 BLK: 35 LOT: 19'
    return _norm(s)


DROP = set(C2.values()) | {'LOOP', 'INTERSTATE', 'IH', 'HWY', 'HIGHWAY', 'US', 'STATE', 'FM', 'SH', 'HISTORIC',
                           'EXPY', 'FWY', 'PKWY'}
RENAME = {'ATANDTCENTER': 'FROSTBANKCENTER', 'ATTCENTER': 'FROSTBANKCENTER', 'ENRIQUEMBARRERA': 'OLD90'}


def street(s):
    """Street name only (no house number): drop directionals and highway words, drop a trailing suffix."""
    t = [x.replace('.', '') for x in (s or '').upper().replace('AT&T', 'ATT').replace(',', ' ').split()]
    t = [x for x in t if x and x not in DROP]
    out = set()
    while t:
        k = ''.join(t).replace('OLDHWY90', 'OLD90'); out.add(RENAME.get(k, k))
        if len(t) > 1 and t[-1] in C1: t = t[:-1]   # also try without trailing suffixes ('MEADOW BEND DR')
        else: break
    return out


def situs_street(s):
    s = (s or '').split(',')[0]
    s = re.sub(r'^\s*[0-9]+(-[0-9]+)?[A-Z]?\s+', '', s)
    s = re.sub(r'\s+SAN ANTONIO$', '', s.strip())
    s = re.sub(r'\b(%s)\s+[0-9]+[A-Z]?$' % '|'.join(sorted(set(C1.values()) - DROP - {'RTE'})), r'\1', s)  # unit after suffix: 'MILITARY DR 7'
    return street(s)


def portal_legals(r):
    out = []
    for o in r.get('out', []):
        t = re.sub(r'^.*Notices/Parcel Details\s*', '', o.get('legal', ''))
        t = re.sub(r'\s*Legal Desc\s*$', '', t).strip().lstrip('"').strip()
        if t: out.append(t)
    return out


def wilson(k, n, z=1.96):
    if not n: return (0, 0)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def main(stage):
    idx = collections.defaultdict(set)
    for l in gzip.open(L + 'bcad_legal.jsonl.gz', 'rt'):
        p, s = json.loads(l)
        k = norm(s) if s and s != '__ERR__' else None
        if k: idx[k].add(p)
    need = set()
    recs = []
    for fn in ['raw.jsonl', 'raw_full.jsonl']:
        if os.path.exists(L + fn):
            for l in open(L + fn): recs.append(json.loads(l))
    # pool rows by address
    by = collections.defaultdict(list); ap_addr = {}; prow = {}
    for l in gzip.open(L + 'pool.jsonl.gz', 'rt'):  # unmatched pool, token and geo links already removed
        r = json.loads(l)
        k = (r['street_key_raw'], r['zip']); by[k].append(r['ap_number']); ap_addr[r['ap_number']] = k; prow[r['ap_number']] = r
    hold = {}
    for fn in ['sample_holdout.jsonl', 'holdout_full.jsonl']:
        if os.path.exists(L + fn):
            for l in open(L + fn): r = json.loads(l); hold[r['ap']] = r['pid']
    cands = []
    for r in recs:
        legs = portal_legals(r)
        keys = {norm(x) for x in legs}
        if not legs or None in keys or len(keys) != 1: continue
        pids = idx.get(next(iter(keys)), set())
        if len(pids) == 1: cands.append((r, legs[0], next(iter(keys)), next(iter(pids)))); need.add(next(iter(pids)))
    situs = {}
    for l in gzip.open(L + 'bcad_situs.jsonl.gz', 'rt'):
        p, s = json.loads(l)
        if p in need: situs[p] = s
    base = set(x.strip() for x in gzip.open(L + 'permit_pids_202.txt.gz', 'rt'))
    part5 = set(x.strip() for x in open(L + 'part5-first-permit-prop-ids.txt'))
    c = {s: collections.Counter() for s in ['pool', 'holdout']}
    for r in recs:
        s = 'holdout' if r['set'] in ('holdout', 'sample_holdout') else 'pool'
        c[s]['done'] += 1
        if r.get('err'): c[s]['err:' + r['err']] += 1
        elif not r.get('out'): c[s]['no_parcel'] += 1
        elif not portal_legals(r): c[s]['parcel_no_legal'] += 1
        else: c[s]['has_legal'] += 1
    links = []; hold_res = []; fp = set(); lk_addr = set()
    for r, leg, key, pid in cands:
        s = 'holdout' if r['set'] in ('holdout', 'sample_holdout') else 'pool'
        c[s]['one_to_one'] += 1
        if s == 'pool':
            pr = prow.get(r['ap'])
            if not pr: c[s]['not_in_pool'] += 1; continue
            ps = street(' '.join(x for x in [pr['predir'], pr['street_name'], pr['suffix'], pr['postdir']] if x))
        else:
            rt = r.get('rowtext', '').split('\t')
            ps = street(' '.join(rt[4:8]) if len(rt) > 8 else '')
        ss = situs_street(situs.get(pid, ''))
        if not (ps & ss): c[s]['street_mismatch'] += 1; continue
        c[s]['linked'] += 1
        if s == 'holdout':
            same = hold.get(r['ap']) == pid; c[s]['hold_same' if same else 'hold_diff'] += 1
            hold_res.append({'ap': r['ap'], 'pid': pid, 'pid188': hold.get(r['ap']), 'same': same, 'legal': leg})
            continue
        addr = ap_addr[r['ap']]
        if addr in lk_addr: continue
        lk_addr.add(addr)
        first = pid not in base and pid not in part5
        if first: fp.add(pid); c[s]['first_permit_addr'] += 1
        for ap in by[addr]:
            links.append({'ap_number': ap, 'bcad_prop_id': pid, 'rule': 'sa-legacy-legal-ncb-blk-lot',
                          'legal': leg, 'key': key, 'permit_address': ' '.join(addr).strip(), 'bcad_situs': situs.get(pid, ''),
                          'probe_ap': r['ap'], 'first_permit': first})
    hs, hn = c['holdout']['hold_same'], c['holdout']['linked']
    res = {'pool': dict(c['pool']), 'holdout': dict(c['holdout']), 'holdout_same_rate': round(hs / hn, 4) if hn else None,
           'holdout_wilson95': [round(x, 4) for x in wilson(hs, hn)], 'linked_addresses': len(lk_addr),
           'linked_permit_rows': len(links), 'first_permit_props_vs_202_and_part5': len(fp),
           'pool_addresses_total': len(by)}
    print(json.dumps(res, indent=1))
    if stage:
        d = os.path.join(os.path.dirname(L.rstrip('/')), 'stage') + '/'; os.makedirs(d, exist_ok=True)
        with gzip.open(d + 'links-sa-legacy-legal.jsonl.gz', 'wt') as f:
            for x in links: f.write(json.dumps(x) + '\n')
        open(d + 'first-permit-prop-ids.txt', 'w').write(''.join(p + '\n' for p in sorted(fp)))
        with open(d + 'holdout.jsonl', 'w') as f:
            for x in hold_res: f.write(json.dumps(x) + '\n')
        json.dump(res, open(d + 'counts.json', 'w'), indent=1)
        fpl = [x for x in links if x['first_permit']]
        seen = set(); uniq = [x for x in fpl if not (x['bcad_prop_id'] in seen or seen.add(x['bcad_prop_id']))]
        rv = random.Random(188).sample(uniq, min(20, len(uniq)))
        with open(d + 'review20.jsonl', 'w') as f:
            for x in rv: f.write(json.dumps(x) + '\n')
    return res


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--base-dir', required=True); a.add_argument('--stage', action='store_true')
    args = a.parse_args()
    L = os.path.join(os.path.abspath(args.base_dir), 'data') + '/'
    main(args.stage)
