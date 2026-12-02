# Parse Alamo Heights ARB "Results" PDFs -> one row per case (case no, meeting date, section, address, outcome).
# usage: .venv/bin/python -I ah_arb_parse.py <capture_dir> <out.csv>
import sys, os, re, csv, glob, json, pymupdf
d, out = sys.argv[1], sys.argv[2]
ADDR = re.compile(r'\b(?:located\s+at|property\s+at|at)\s+(\d{2,5}[A-Z]?(?:\s*[-&]\s*\d{2,5})?\s+(?:[NSEW]\.?\s+)?[A-Z][A-Za-z\.\']*(?:\s+[A-Z][A-Za-z\.\']*){0,3})', re.S)
SECT = re.compile(r'^\s*([A-Z][A-Z &/\-]{3,})\s*$')
rows = []
for p in sorted(glob.glob(os.path.join(d, '*.pdf'))):
    rc = json.load(open(p + '.receipt.json'))
    m = re.search(r'(\d{1,2})\.(\d{1,2})\.(\d{4})', os.path.basename(p))
    mdate = f'{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}' if m else ''
    try: txt = '\n'.join(pg.get_text() for pg in pymupdf.open(p))
    except Exception: continue
    sect = ''; parts = re.split(r'(Case\s+No\.?\s*[0-9]{3,5}[A-Z]?)', txt)
    pre = parts[0]
    for i in range(1, len(parts), 2):
        for l in pre.split('\n'):
            s = SECT.match(l)
            if s and 'ARCHITECTURAL' not in s.group(1) and 'RESULTS' not in s.group(1): sect = s.group(1).strip()
        body = parts[i + 1] if i + 1 < len(parts) else ''
        blk = re.split(r'\n\s*[A-Z]\.\s*\n|ADJOURNMENT', body)[0]
        flat = ' '.join(blk.split())
        a = ADDR.search(flat)
        out_m = re.search(r'(Approved[^.]*|Denied[^.]*|Tabled[^.]*|Withdrawn[^.]*|Declared[^.]*|Postponed[^.]*)\.?\s*$', flat)
        rows.append({'meeting_date': mdate, 'case_no': re.sub(r'\D', '', parts[i]) + (flat[:1] if re.match(r'[A-Z]\s', flat[:2]) else ''),
                     'section': sect, 'address': re.split(r'[.,(]|\s(?:Approved|Denied|Tabled|Rescheduled|Withdrawn|Declared|No|In|Under|For|To|And|Postponed)\b', a.group(1))[0].strip() if a else '', 'zip': '78209',
                     'outcome': out_m.group(1)[:120] if out_m else '', 'text': flat[:400],
                     'source_url': rc['source_http_request']['url']})
        pre = body
w = csv.DictWriter(open(out, 'w', newline=''), fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print('rows', len(rows), 'with address', sum(1 for r in rows if r['address']), 'distinct cases', len({r['case_no'] for r in rows}))
