"""Scan PDFs for permit-related pages. args: out.json pdf..."""
import sys, json, re, pypdf
out = {}
for f in sys.argv[2:]:
    try:
        r = pypdf.PdfReader(f)
    except Exception as e:
        out[f] = {'error': str(e)}; continue
    pages = []
    empty = 0
    for i, p in enumerate(r.pages):
        try:
            t = p.extract_text() or ''
        except Exception as e:
            t = ''
        if len(t.strip()) < 20: empty += 1
        hits = {
            'permit_number_hdr': 'Permit number' in t,
            'submitted_hdr': 'Submitted date' in t,
            'inspection_hdr': 'Inspection name' in t,
            'bldg': len(re.findall(r'\b[A-Z]{2,5}-20\d\d-\d+', t)),
            'iworq': 'iworq' in t.lower(),
            'cloudpermit': 'cloudpermit' in t.lower(),
            'permit_word': len(re.findall(r'(?i)permit', t)),
            'community_dev': 'COMMUNITY DEVELOPMENT' in t.upper(),
        }
        if hits['permit_number_hdr'] or hits['bldg'] or hits['iworq'] or hits['cloudpermit'] or hits['permit_word'] >= 3:
            pages.append({'page': i + 1, **hits, 'head': ' '.join(t.split())[:160]})
    out[f] = {'n_pages': len(r.pages), 'empty_text_pages': empty, 'pages': pages}
    print(f.rsplit('/', 1)[1], len(r.pages), 'empty', empty, 'hits', [(p['page'], p['bldg'], p['submitted_hdr']) for p in pages if p['permit_number_hdr'] or p['bldg']], flush=True)
json.dump(out, open(sys.argv[1], 'w'), indent=1)
