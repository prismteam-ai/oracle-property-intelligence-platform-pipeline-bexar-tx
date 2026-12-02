"""Extract permit-list rows. args: out_prefix pdf...  (treats PDFs as untrusted data; text only)"""
import sys, re, json, csv, pypdf

PERMIT_CP = re.compile(r'^(?:[A-Z]{2,5}-20\d\d-\d+)$')
DATE = re.compile(r'^\d{1,2}/\d{1,2}/\d{2,4}$')
NUM = re.compile(r'^\$?[\d,]+(?:\.\d+)?$')
STATUS = {'Issued', 'Submitted', 'In review', 'Approved', 'Closed', 'Draft', 'Completed', 'Cancelled',
          'Canceled', 'Expired', 'Rejected', 'Withdrawn', 'Ready for issuance', 'Under review', 'Pending', 'Active'}

def cloudpermit(page):
    t = page.extract_text(extraction_mode='layout')
    lines = t.splitlines()
    hdr = next((l for l in lines if l.strip().startswith('Permit number')), '')
    has = {k: k in hdr for k in ['Category', 'Work type', 'Work target', 'Status', 'Submitted date', 'Issued date', 'Cost of construction']}
    rows = []
    for l in lines:
        f = [x for x in re.split(r'\s{2,}', l.strip()) if x]
        if not f or not PERMIT_CP.match(f[0]):
            continue
        rec = {'permit_number': f[0], 'address': f[1] if len(f) > 1 else ''}
        rest = f[2:]
        dates, cost, status, mid = [], '', '', []
        for x in rest:
            if DATE.match(x): dates.append(x)
            elif NUM.match(x): cost = x
            elif x in STATUS: status = x
            else: mid.append(x)
        names = [k for k in ['Category', 'Work type', 'Work target'] if has[k]]
        vals = dict(zip(names, mid))
        if len(mid) > len(names):
            vals[names[-1]] = ' '.join(mid[len(names) - 1:])
        rec['category'] = vals.get('Category', '')
        rec['work_type'] = vals.get('Work type', '')
        rec['work_target'] = vals.get('Work target', '')
        sub = iss = ''
        if has['Submitted date'] and dates: sub = dates[0]
        if has['Issued date'] and len(dates) > 1: iss = dates[1]
        rec.update(submitted=sub, issued=iss, cost=cost, status=status)
        rows.append(rec)
    return rows, hdr.strip()

def iworq(page):
    fr = []
    def v(text, cm, tm, fd, fs):
        if text.strip():
            x = cm[0] * tm[4] + cm[2] * tm[5] + cm[4]
            y = cm[1] * tm[4] + cm[3] * tm[5] + cm[5]
            fr.append([y, x, text.strip()])
    page.extract_text(visitor_text=v)
    fr.sort(key=lambda a: (-a[0], a[1]))
    # header band: fragments from first 'Permit' header to first data anchor
    anchors_idx = [i for i, f in enumerate(fr) if DATE.match(f[2]) or re.match(r'^\d{3,5}$', f[2])]
    srch = next((i for i, f in enumerate(fr) if f[2].startswith('Search')), None)
    hdr_start = (srch + 1) if srch is not None else next((i for i, f in enumerate(fr) if f[2].startswith('Permit') and f[2] != 'Permit Report'), None)
    if hdr_start is None: return [], ''
    first_data = next((i for i in anchors_idx if i > hdr_start), None)
    if first_data is None: return [], ''
    cols = {}
    for y, x, s in fr[hdr_start:first_data]:
        k = next((c for c in cols if abs(c - x) < 4), x)
        cols.setdefault(k, []).append(s)
    colnames = {}
    for x, parts in cols.items():
        lab = ' '.join(parts)
        if 'Valuation' in lab: n = 'cost'
        elif 'Payments' in lab: n = 'payments'
        elif 'Address' in lab: n = 'address'
        elif 'Name' in lab: n = 'name'
        elif ('Type' in lab or lab == 'Permit') and 'Date' not in lab: n = 'category'
        elif 'Date' in lab and 'Type' in lab: n = 'date+type'
        elif '#' in lab: n = 'permit_number'
        elif 'Date' in lab: n = 'submitted'
        else: n = '?' + lab
        colnames[x] = n
    xs = sorted(colnames)
    hdr = ' | '.join(colnames[x] for x in xs)
    def col(x):
        best = max([c for c in xs if c - 6 <= x] or [xs[0]])
        return colnames[best]
    pnl = [x for x in xs if colnames[x] == 'permit_number']
    if not pnl:
        return fallback(page), 'FALLBACK-regex (merged text runs)'
    pn_x = pnl[0]
    rows, cur = [], None
    for y, x, s in fr[first_data:]:
        c = col(x)
        if c == 'permit_number' and re.match(r'^\d{3,5}$', s):
            cur = {'permit_number': s, 'y': y}
            rows.append(cur)
            # pick up same-line fragments that came earlier (left of permit col)
            for y2, x2, s2 in fr[first_data:]:
                if abs(y2 - y) < 1 and x2 < pn_x - 6:
                    cc = col(x2)
                    cur[cc] = (cur.get(cc, '') + ' ' + s2).strip()
            continue
        if cur is None or x < pn_x - 6 and abs(y - cur['y']) < 1:
            continue
        if x < pn_x - 6:  # date col fragment on a new row line: handled when permit anchor seen
            continue
        cur[c] = (cur.get(c, '') + ' ' + s).strip()
    out = []
    for r in rows:
        if 'date+type' in r:  # split "6/1/2026 Special Events" style merges
            m = re.match(r'^(\d{1,2}/\d{1,2}/\d{4})\s*(.*)$', r.pop('date+type'))
            if m: r['submitted'] = m.group(1); r['category'] = (m.group(2) + ' ' + r.get('category', '')).strip()
        cost = r.get('cost', '')
        if cost and not NUM.match(cost):  # trailing page-total fragment
            cost = cost.split()[0]
        out.append({'permit_number': r['permit_number'], 'address': r.get('address', ''),
                    'category': r.get('category', ''), 'work_type': '', 'work_target': '',
                    'submitted': r.get('submitted', ''), 'issued': '', 'cost': cost,
                    'name': r.get('name', '')})
    return out, hdr

def fallback(page):
    out = []
    for l in (page.extract_text() or '').splitlines():
        m = re.match(r'^(\d{1,2}/\d{1,2}/20\d\d) (\d{4})\b', l)
        if m:
            out.append({'permit_number': m.group(2), 'address': '', 'category': '', 'work_type': '', 'work_target': '',
                        'submitted': m.group(1), 'issued': '', 'cost': '', 'name': ''})
    return out

res = []
for f in sys.argv[2:]:
    r = pypdf.PdfReader(f)
    for i, p in enumerate(r.pages):
        try: t = p.extract_text() or ''
        except Exception: continue
        kind = None
        if 'Permit number' in t and 'Municipal address' in t and 'Inspection name' not in t and 'Invoice' not in t and 'Fee item' not in t:
            kind = 'cloudpermit'
        elif 'Project/Resident/Business' in t and 'Valuation' in t and 'Payment Date' not in t.replace('\n', ' ') and 'Payment\nDate' not in t:
            kind = 'iworq'
        if not kind: continue
        rng = re.search(r'(\d\d)/01/(20\d\d)\s*-\s*\d\d/\d\d/20\d\d', t)
        rows, hdr = (cloudpermit if kind == 'cloudpermit' else iworq)(p)
        if kind == 'iworq':
            fb = fallback(p)
            if len(fb) > len(rows): rows, hdr = fb, 'FALLBACK-regex (column parse failed)'
        res.append({'file': f.rsplit('/', 1)[1], 'page': i + 1, 'kind': kind, 'header': hdr,
                    'range_month': f"{rng.group(2)}-{rng.group(1)}" if rng else None, 'rows': rows})
        print(f.rsplit('/', 1)[1][:40], i + 1, kind, len(rows), hdr[:120], flush=True)
json.dump(res, open(sys.argv[1], 'w'), indent=1)
