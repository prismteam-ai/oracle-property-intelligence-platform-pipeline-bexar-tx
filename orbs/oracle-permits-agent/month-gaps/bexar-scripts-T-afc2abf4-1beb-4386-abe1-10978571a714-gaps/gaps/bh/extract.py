"""extract.py out.jsonl file.pdf...: pull permit rows from Balcones Heights monthly building reports.
Inspection lists (date, permit#, type, address) and Permit Fee Reports (date, permit#, type, valuation),
text layer via word positions; falls back to <file>.ocr.txt lines for scanned pages."""
import sys, re, json, os, urllib.parse, pymupdf
BASE = 'https://bhtx.gov/Documents/Government/City Council/Agenda & Minutes/'
SKIP = re.compile(r'garage sale|pavilion|event|vendor|temporary|alarm', re.I)
DATE = re.compile(r'^(\d{1,2})/(\d{1,2})/(\d{4})$')
ADDR = re.compile(r'\b(\d{2,5}\s*(?:[NSEW]\.?\s)?(?:IH|NW|Loop|[A-Z][a-z]+).*)$')
src = {}
for l in open('/tmp/gaps/bh/packets.tsv'):
    src[os.path.basename(l.strip())[:-4]] = l.strip()

def url(f):
    b = os.path.basename(f)[:-4]
    pk = b.split('__')[0]
    u = src.get(pk, '')
    return u + ('#embedded=' + b.split('__')[1] if '__' in b else '')

def lines_text(page):
    ls = {}
    for w in page.get_text('words'):
        ls.setdefault(round(w[1] / 4), []).append(w)
    return [' '.join(w[4] for w in sorted(v, key=lambda w: w[0])) for k, v in sorted(ls.items())]

out = open(sys.argv[1], 'a')
n = 0
for f in sys.argv[2:]:
    d = pymupdf.open(f)
    ocr = {}
    if os.path.exists(f[:-4] + '.ocr.txt'):
        for m in re.finditer(r'=== page (\d+)\n(.*?)(?==== page|\Z)', open(f[:-4] + '.ocr.txt').read(), re.S):
            ocr[int(m.group(1))] = m.group(2).splitlines()
    for i, p in enumerate(d):
        ls, how = lines_text(p), 'text'
        if len(''.join(ls)) < 50 and (i + 1) in ocr:
            ls, how = ocr[i + 1], 'ocr'
        blob = ' '.join(ls)
        fee = 'Permit Fee Report' in blob
        insp = re.search(r'BUILDING DEPARTMENT INSPECT', blob)
        if not (fee or insp):
            continue
        for l in ls:
            t = l.strip().split()
            if len(t) < 3 or not DATE.match(t[0]) or not re.match(r'^(PR)?\d{3,5},?$', t[1]):
                continue
            mo, dy, yr = DATE.match(t[0]).groups()
            rest = ' '.join(t[2:])
            if SKIP.search(rest):
                continue
            r = {'permit_number': t[1].rstrip(','), 'source_pdf_url': url(f), 'page': i + 1, 'extraction': how}
            if fee:
                r.update(kind='permit_fee_report', issue_date=f'{yr}-{int(mo):02d}-{int(dy):02d}',
                         work_description=re.sub(r'\s+[\d,]+\.\d\d\s+\$.*$', '', rest), address=None,
                         valuation=(re.search(r'([\d,]+\.\d\d)\s+\$', rest) or [None, None])[1])
            else:
                m = ADDR.search(rest)
                r.update(kind='inspection_report', inspection_date=f'{yr}-{int(mo):02d}-{int(dy):02d}',
                         work_description=(rest[:m.start()] if m else rest).strip(), address=m.group(1).strip() if m else None)
            r['raw'] = l.strip()
            out.write(json.dumps(r) + '\n'); n += 1
print(n)
