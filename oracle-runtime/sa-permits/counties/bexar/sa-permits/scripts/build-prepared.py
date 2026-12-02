"""Build one Transform v2 prepared ZIP per BCAD property from Legacy Permit Data Portal captures.

  python3 -I build-prepared.py --exports <dir> --details <dir> --published <published.json>
      --situs <situs.tsv> --out <dir> [--only <pid,...>]

- exports:   issued-date window XLSX exports + <file>.receipt.json (lpdp-capture.mjs)
- details:   detail containers <A/P#>.html + receipts (lpdp-capture.mjs detail)
- published: exact Seed entities + County property record per BCAD account (fetch-published.py)
- situs:     BCAD seed situs addresses: <street part> <zip> <prop_id> <property_cid>, from the
             published TX/bexar/county group (address joined through address_has_parcel)

Scope: Iss. Date <= 2020-11-29 (the published group starts 2020-11-30). Rows issued later are
reported, never transformed. Matching is deterministic and exact; anything else stays unlinked:
  rule 1  street key (Str# PreDir StrName Suffix PostDir) + ZIP == one BCAD account
  rule 2  ZIP blank in Hansen and the street key names exactly one BCAD account countywide
  two or more accounts -> ambiguous (unlinked); none -> unmatched (unlinked)
"""
import argparse, collections, datetime, hashlib, json, os, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xlsx_rows import rows as xlsx_rows

BOUNDARY = datetime.date(2020, 11, 29)

def street_key(r):
    return ' '.join(r.get(k, '').strip() for k in ('Str#', 'PreDir', 'Str Name', 'Suffix', 'PostDir') if r.get(k, '').strip())

def load_exports(d):
    out, seen, dup = [], set(), 0
    for f in sorted(os.listdir(d)):
        if not f.endswith('.xlsx'): continue
        rec = json.load(open(os.path.join(d, f + '.receipt.json')))
        it = list(xlsx_rows(os.path.join(d, f))); hdr = it[0]
        for i, vals in enumerate(it[1:], start=2):
            r = {h: (vals[j] if j < len(vals) and vals[j] is not None else '') for j, h in enumerate(hdr)}
            if r['A/P #'] in seen: dup += 1; continue
            seen.add(r['A/P #'])
            r['_source'] = {'file': rec['file'], 'sha256': rec['sha256'], 'xlsx_row': i, 'captured_at': rec['captured_at']}
            out.append(r)
    return out, dup

def issued(r):
    m, d, y = r['Iss. Date'].split('/'); return datetime.date(int(y), int(m), int(d))

def main():
    ap = argparse.ArgumentParser()
    for a in ('--exports', '--details', '--published', '--situs', '--out'): ap.add_argument(a, required=True)
    ap.add_argument('--only', default='')
    a = ap.parse_args()
    situs = collections.defaultdict(list); by_key = collections.defaultdict(set)
    for line in open(a.situs):
        k, z, pid, pc = line.rstrip('\n').split('\t'); situs[(k, z)].append(pid); by_key[k].add(pid)
    pub = json.load(open(a.published))
    rows, dup = load_exports(a.exports)
    report = collections.Counter(); report['duplicate_rows_across_windows'] = dup
    linked = collections.defaultdict(list); unlinked = []
    for r in rows:
        if issued(r) > BOUNDARY:
            report['out_of_scope_issued_after_2020_11_29'] += 1; continue
        k, z = street_key(r), r['Zip'].strip()
        cands = situs.get((k, z), []) if z else sorted(by_key.get(k, []))
        basis = 'street+zip' if z else 'street-unique-no-zip'
        if len(cands) == 1:
            report[f'linked:{basis}'] += 1; linked[cands[0]].append(r)
        else:
            reason = 'ambiguous' if cands else ('no-street-number' if not r['Str#'].strip() else 'unmatched')
            report[f'unlinked:{reason}'] += 1
            unlinked.append({'permit_number': r['A/P #'], 'reason': reason, 'candidates': cands, 'key': k, 'zip': z, 'source': r['_source']})
    only = [p for p in a.only.split(',') if p]
    os.makedirs(a.out, exist_ok=True)
    built = []
    for pid in (only or sorted(linked)):
        if pid not in pub or pid not in linked: report['skipped_no_published_record_or_no_permit'] += 1; continue
        p = pub[pid]; caps = [{'name': 'property', 'path': 'captures/property.json'}, {'name': 'permits', 'path': 'captures/permits.json'}]
        files = {'parcel.json': p['parcel'], 'address.json': p['address'], 'captures/property.json': p['property']}
        details = []
        for r in linked[pid]:
            ap_ = r['A/P #']; h = os.path.join(a.details, ap_ + '.html')
            if os.path.exists(h):
                name = f'detail_{ap_.lower()}'; details.append(name)
                caps.append({'name': name, 'path': f'captures/{name}.html'})
                files[f'captures/{name}.html'] = open(h, encoding='utf-8').read()
        files['captures/permits.json'] = {'bcad_prop_id': pid, 'details': details, 'rows': linked[pid]}
        files['captures.json'] = {'version': 2, 'captures': caps}
        zp = os.path.join(a.out, f'{pid}.zip')
        with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
            for n, v in sorted(files.items()):
                z.writestr(n, v if isinstance(v, str) else json.dumps(v, indent=1, sort_keys=True))
        built.append({'pid': pid, 'zip': zp, 'property_cid': p['property_cid'], 'permits': [r['A/P #'] for r in linked[pid]], 'details': details})
    json.dump({'report': dict(report), 'built': built, 'unlinked': unlinked}, open(os.path.join(a.out, 'build-report.json'), 'w'), indent=1)
    print(json.dumps(dict(report), indent=1)); print(len(built), 'prepared ZIPs')

if __name__ == '__main__':
    main()
