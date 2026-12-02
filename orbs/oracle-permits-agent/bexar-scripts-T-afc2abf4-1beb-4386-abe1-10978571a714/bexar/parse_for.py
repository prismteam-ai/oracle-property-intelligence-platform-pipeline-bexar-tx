"""Parse Fair Oaks Ranch 'PROJECT MASTER REPORT' PDFs into JSONL permit rows.
usage: parse_for.py <pdf-dir> <out.jsonl>"""
import sys, re, json, glob, os, pymupdf

def lines(path):
    doc = pymupdf.open(path)
    for p in doc:
        # sort spans by y then x so label/value pairs on one row stay together
        rows = {}
        for b in p.get_text('dict')['blocks']:
            for l in b.get('lines', []):
                for s in l['spans']:
                    y = round(s['bbox'][1] / 3)
                    rows.setdefault(y, []).append((s['bbox'][0], s['text']))
        for y in sorted(rows):
            yield ' '.join(t for _, t in sorted(rows[y])).strip()

D = r'(\d{1,2}/\d{2}/\d{4})'
out = []
for f in sorted(glob.glob(os.path.join(sys.argv[1], '*.pdf'))):
    adid = os.path.basename(f)[:-4]
    cur = None
    try:
        ls = list(lines(f))
    except Exception as e:
        print('ERR', f, e); continue
    for ln in ls:
        m = re.match(r'PROJECT:\s*(\d+)\s*-\s*(.*?)\s+TYPE:\s*(\S+)\s+(.*)$', ln)
        if m:
            cur = dict(adid=adid, permit=m.group(1), desc=m.group(2).strip(), type_code=m.group(3), type_name=m.group(4).strip())
            out.append(cur); continue
        if not cur: continue
        if ln.startswith('PROPERTY:'):
            cur['property'] = re.sub(r'\s+', ' ', ln[9:]).strip()
        elif ln.startswith('APPLIED DATE:'):
            for k, lab in (('applied', 'APPLIED DATE'), ('issued', 'ISSUED DATE'), ('expires', 'EXPIRATION DATE'), ('completed', 'COMPLETION DATE')):
                mm = re.search(lab + r':\s*' + D, ln)
                cur[k] = mm.group(1) if mm else None
        elif ln.startswith('CONTRACTOR:'):
            cur['contractor'] = re.sub(r'\s+', ' ', ln[11:].split('ISSUED TO:')[0]).strip()
        elif ln.startswith('STATUS:'):
            cur['status'] = ln[7:].split('BALANCE')[0].strip()
        elif ln.startswith('DWELLING TYPE:'):
            cur['dwelling'] = ln
with open(sys.argv[2], 'w') as fo:
    for r in out: fo.write(json.dumps(r) + '\n')
print('rows', len(out), 'unique permits', len({r['permit'] for r in out}))
