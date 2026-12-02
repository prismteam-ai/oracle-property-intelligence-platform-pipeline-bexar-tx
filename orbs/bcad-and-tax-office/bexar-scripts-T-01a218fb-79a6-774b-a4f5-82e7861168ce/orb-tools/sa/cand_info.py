"""Unit number, legal description, use code, roll code and land+improvement value for every candidate pid of ambiguous rows, from BCAD captures.
Usage: cand_info.py <shared-dir> <captures-dir> <out.tsv>"""
import json, os, sys, zipfile

sh, cap, out = sys.argv[1:4]
pids = set()
for l in open(f"{sh}/unl.jsonl"):
    r = json.loads(l)
    if r['reason'] != 'unmatched':
        pids.update(r['cands'])
miss = 0
with open(out, "w") as fh:
    for p in sorted(pids):
        z = f"{cap}/{p[-3:].zfill(3)}/{p}.zip"
        try:
            with zipfile.ZipFile(z) as zf:
                d = json.loads(zf.read(f"{p}.json"))['detail_2026']['response']
        except (FileNotFoundError, KeyError, TypeError, zipfile.BadZipFile):
            miss += 1
            continue
        loc, val = d.get('Location') or {}, d.get('Values') or {}
        clean = lambda s: ' '.join(str(s or '').split())
        use = (val.get('PropertyUseCode') or {}).get('Description')
        worth = sum(val.get(k) or 0 for k in ('LandHstdValue', 'LandNonHstdValue', 'ImprvHstdValue', 'ImprvNonHstdValue'))
        fh.write('\t'.join([p, clean(loc.get('UnitNumber')), clean(val.get('LegalDescription')),
                            clean(val.get('LegalDescription2')), clean(use), clean(val.get('RollCode')),
                            str(worth)]) + '\n')
print(json.dumps({"cand_pids": len(pids), "missing_capture": miss}))
