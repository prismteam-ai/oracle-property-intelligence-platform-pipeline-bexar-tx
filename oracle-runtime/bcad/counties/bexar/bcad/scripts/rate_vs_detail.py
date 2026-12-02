"""Compare per-entity rows of taxing-jurisdiction-and-rate with detail TaxingJurisdictions.
Usage: rate_vs_detail.py <prepared-dir>"""
import json, os, sys, zipfile
keys_only_rate, diffs, n = set(), [], 0
for f in sorted(os.listdir(sys.argv[1])):
    if not f.endswith('.zip'): continue
    rid = f[:-4]; d = json.loads(zipfile.ZipFile(os.path.join(sys.argv[1], f)).read(rid + '.json'))
    for k in d:
        if not k.startswith('rate_'): continue
        y = k[5:]; rate = d[k]['response']; det = d[f'detail_{y}']['response']['TaxingJurisdictions']['Details']
        dm = {r['entity_id']: r for r in det}
        if len(rate) != len(det): diffs.append((rid, y, 'row count', len(rate), len(det)))
        for r in rate:
            n += 1; m = dm.get(r['entity_id'])
            if not m: diffs.append((rid, y, 'entity missing in detail', r['entity_id'])); continue
            for c, v in r.items():
                if c not in m: keys_only_rate.add(c); continue
                if (float(v) if isinstance(v, (int, float)) and v is not None else v) != (float(m[c]) if isinstance(m[c], (int, float)) and m[c] is not None else m[c]):
                    diffs.append((rid, y, r['entity_id'], c, v, m[c]))
print('rate rows compared', n, '| value differences', len(diffs), '| columns only in rate:', sorted(keys_only_rate))
for x in diffs[:10]: print('  ', x)
