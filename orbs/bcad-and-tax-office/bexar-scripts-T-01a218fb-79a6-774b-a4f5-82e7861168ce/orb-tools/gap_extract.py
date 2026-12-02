"""Gap map extract: one TSV row per BCAD capture zip (2026 detail) with
pid, property type code, roll code, state code (first improvement, else first land segment, else Values),
use code, year built (main-area detail of the first improvement, else the earliest detail), city (first taxing
entity named CITY OF / TOWN OF / VILLAGE OF / SAN ANTONIO CITY), situs city, situs zip.
Usage: gap_extract.py <worker> <nworkers> <out.tsv> <captures-root> ...  (zips listed by find, split by index)"""
import json, os, re, sys, zipfile

wk, nw, out, roots = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4:]
CITY = re.compile(r"\b(CITY OF|TOWN OF|VILLAGE OF)\b|\bCITY\b")
files = sorted(os.path.join(d, f) for r in roots for d, _, fs in os.walk(r) for f in fs if f.endswith('.zip'))
with open(out, 'w') as fh:
    for i, p in enumerate(files):
        if i % nw != wk:
            continue
        pid = os.path.basename(p)[:-4]
        try:
            with zipfile.ZipFile(p) as z:
                d = json.loads(z.read(f"{pid}.json"))
        except Exception as e:
            fh.write(f"{pid}\tERR\t{type(e).__name__}\n"); continue
        r = d.get('detail_2026') or {}
        r = r.get('response', r) if isinstance(r, dict) else {}
        if not r:
            fh.write(f"{pid}\tNODETAIL\n"); continue
        v = r.get('Values') or {}
        imps = r.get('Improvements') or []
        sc = ''
        for im in imps:
            sc = ((im.get('ImprvStateCode') or {}).get('Code') or '').strip()
            if sc:
                break
        if not sc:
            for ld in r.get('Land') or []:
                sc = (ld.get('StateCode') or '').strip()
                if sc:
                    break
        if not sc:
            sc = (v.get('StateCode') or '').strip() if isinstance(v.get('StateCode'), str) else ''
        yb = ''
        if imps:
            det = imps[0].get('Details') or []
            m = [x.get('YearBuilt') for x in det if x.get('IsMainArea') and x.get('YearBuilt')]
            a = [x.get('YearBuilt') for im in imps for x in (im.get('Details') or []) if x.get('YearBuilt')]
            yb = str(m[0] if m else min(a) if a else '')
        city = ''
        for e in ((r.get('TaxingJurisdictions') or {}).get('Details') or []):
            n = (e.get('entity_file_as_name') or '').strip().upper()
            if CITY.search(n) and 'COUNTY' not in n and 'ISD' not in n and 'COLLEGE' not in n:
                city = n; break
        loc = r.get('Location') or {}
        fh.write('\t'.join([pid, ((r.get('PropertyTypeCode') or {}).get('Code') or '').strip(),
                            (v.get('RollCode') or '').split('|')[0], sc,
                            ((v.get('PropertyUseCode') or {}).get('Code') or '').strip(), yb, city,
                            (loc.get('City') or '').strip().upper(), (loc.get('Zip') or '').strip()]) + '\n')
