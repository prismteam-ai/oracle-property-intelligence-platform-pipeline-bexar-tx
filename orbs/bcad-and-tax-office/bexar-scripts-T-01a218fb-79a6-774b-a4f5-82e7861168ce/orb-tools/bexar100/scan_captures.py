"""Scan BCAD capture zips (detail_2026): per property, state categories (land + improvement state codes),
UDI owner count and referenced PropertyIds, total-exemption flag, ARB appeal count, exemptions, owner id, PropertyCreatedDate, 2026 market value. Writes one TSV line per property.
Usage: scan_captures.py <captures-root> <out.tsv> [sample_n seed]"""
import glob, json, os, random, sys, zipfile

root, out = sys.argv[1], sys.argv[2]
files = glob.glob(f"{root}/*/*.zip")
if len(sys.argv) > 3:
    files = random.Random(int(sys.argv[4])).sample(files, int(sys.argv[3]))
TOTAL_EX = ('EX-XV', 'EX-XD', 'EX-XG', 'EX-XI', 'EX-XJ', 'EX-XL', 'EX-XR', 'EX-XU', 'EX-XN', 'EX366', 'EX')


def cat(code):
    c = (code or '').strip().upper()
    if not c:
        return ''
    return c[:2] if c[:2] in ('C1', 'D1', 'D2', 'F1', 'F2', 'G1', 'G3', 'L1', 'L2', 'M1') or c[0] == 'J' and len(c) > 1 else c[0]


with open(out, 'w') as fh:
    for f in files:
        pid = os.path.basename(f)[:-4]
        try:
            with zipfile.ZipFile(f) as z:
                d = json.loads(z.read(f"{pid}.json")).get('detail_2026') or {}
        except Exception as e:  # noqa: BLE001
            fh.write(f"{pid}\tERR\t\t\t\t\t{type(e).__name__}\n"); continue
        r = d.get('response') or {}
        t = (r.get('PropertyTypeCode') or {}).get('Code') or ''
        cats = sorted({cat(x.get('StateCode')) for x in r.get('Land') or []} |
                      {cat((x.get('ImprvStateCode') or {}).get('Code')) for x in r.get('Improvements') or []} - {''})
        uo = r.get('UdiOwners') or []
        udi = len(uo)
        udi_pids = ','.join(sorted({str(x.get('PropertyId')) for x in uo}))
        owner = str((r.get('Owner') or {}).get('OwnerId') or '')
        ex = sorted({(x.get('ExemptionTypeCode') or '').strip() for x in r.get('Exemptions') or []} - {''})
        tot = any(e in TOTAL_EX or e.startswith('EX-X') for e in ex)
        arb = len(r.get('Appeals') or [])
        created = (r.get('PropertyCreatedDate') or '')[:10]
        r26 = [x for x in r.get('RollHistory') or [] if str(x.get('Year')) == '2026']
        mv26 = str(r26[0].get('MarketValue')) if r26 else ''
        fh.write('\t'.join([pid, t, ','.join(cats), str(udi), '1' if tot else '0', str(arb), ','.join(ex)[:120], udi_pids, owner, created, mv26]) + '\n')
