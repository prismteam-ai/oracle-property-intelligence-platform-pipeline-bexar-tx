"""Extract rows from a "BUILDINGS $100,000 AND OVER" page image (word-level tesseract geometry).

usage: python3 -I extract.py IMAGE.jpg [IMAGE.jpg ...]  -> JSON lines on stdout
Each permit row: date, permit, owner, house, street, unit, valuation, contractor, desc, y (page px).
Rows anchor on the permit-number token at the left; the valuation/contractor sit ~5-15 px lower
and the work description on the next line, so cells are gathered by geometry, not by OCR line.
"""
import json, os, re, subprocess, sys, tempfile

S = 2.0
MONEY = re.compile(r'^\$?\d{1,3}(?:[,.]\d{3})+[,.]?$')
PERMIT = re.compile(r'^[0-9OIlSBG]{4,6}[A-Z0-9]?$')


VARIANTS = {'g2': (2.0, []), 'g3': (3.0, []), 's3': (3.0, ['-sharpen', '0x1'])}


def words_of(img, variant='g2'):
    S, extra = VARIANTS[variant]
    with tempfile.TemporaryDirectory() as d:
        big = os.path.join(d, 'g.png')
        subprocess.run(['magick', img, '-colorspace', 'gray', '-resize', f'{int(S*100)}%', *extra, big], check=True)
        out = subprocess.run(['tesseract', big, '-', '--psm', '6', 'tsv'], capture_output=True, text=True).stdout
    ws = []
    for l in out.splitlines()[1:]:
        p = l.split('\t')
        if len(p) == 12 and p[0] == '5' and p[11].strip():
            ws.append(dict(x=int(p[6]) / S, y=int(p[7]) / S, w=int(p[8]) / S, h=int(p[9]) / S, t=p[11]))
    return ws


def header(ws):
    h = {}
    for w in ws:
        k = re.sub(r'[^A-Z]', '', w['t'].split('/')[0].upper())
        if k in ('PERMIT', 'HOUSE', 'STREET', 'BLDG', 'VALUATION', 'CONTRACTOR', 'OWNER') and w['y'] < 900:
            h.setdefault(k, []).append(w)
    out = {k: v[0] for k, v in h.items()}
    if 'HOUSE' in out:  # header words sit on the HOUSE line (descriptions also say BLDG, PERMIT, ...)
        hy = out['HOUSE']['y']
        out = {k: min(v, key=lambda w: abs(w['y'] - hy)) for k, v in h.items()}
        out = {k: w for k, w in out.items() if abs(w['y'] - hy) < 25}
    if 'PERMIT' in h and 'HOUSE' in h:
        # "PERMIT DATE | PERMIT NO." in the 1990s CE1/1110 layout: the number column is the rightmost PERMIT
        hy = out['HOUSE']['y']
        same = [w for w in h['PERMIT'] if abs(w['y'] - hy) < 25 and w['x'] < out['HOUSE']['x']]
        if same:
            out['PERMIT'] = max(same, key=lambda w: w['x'])
    return out


def page_title(ws):
    return ' '.join(w['t'] for w in sorted(ws, key=lambda w: (round(w['y'] / 12), w['x'])) if w['y'] < 160)


def extract(img, variant='g2'):
    ws = words_of(img, variant)
    h = header(ws)
    title = page_title(ws).upper()
    if not all(k in h for k in ('PERMIT', 'HOUSE', 'VALUATION')):
        return [], dict(img=img, error='no header', title=title[:200])
    P, H, V = h['PERMIT']['x'], h['HOUSE']['x'], h['VALUATION']['x']
    B = h['BLDG']['x'] if 'BLDG' in h else (h['STREET']['x'] + 125 if 'STREET' in h else None)
    C = h['CONTRACTOR']['x'] if 'CONTRACTOR' in h else V + 120
    top = max(h['HOUSE']['y'], h['VALUATION']['y']) + 8
    body = [w for w in ws if w['y'] > top]
    for w in body:
        w['t'] = re.sub(r'^[^\w$]+|[^\w]+$', '', w['t']) or w['t']
    anchors = sorted((w for w in body if P - 70 <= w['x'] <= P + 45 and PERMIT.match(w['t'])
                      and len(re.findall(r'\d', w['t'])) >= 3), key=lambda w: w['y'])
    for w in body:
        if V - 90 <= w['x'] <= C + 10:
            w['t'] = w['t'].lstrip('$')
    vals = sorted((w for w in body if V - 90 <= w['x'] <= C + 10 and MONEY.match(w['t'])),
                  key=lambda w: w['y'])
    rows = []
    # the valuation/house cells sit a few px below the permit in most layouts but above it on
    # some skewed scans; use whichever vertical window fills more rows on this page
    def pick(ws_, lo, hi):
        out = []
        for a in anchors:
            v = [w for w in ws_ if lo <= w['y'] - a['y'] <= hi]
            out.append(v[0] if v else None)
        return out
    vy = max((pick(vals, -4, 22), pick(vals, -11, 6)), key=lambda o: sum(x is not None for x in o))
    housew = [w for w in body if H - 70 <= w['x'] <= H + 60
              and re.fullmatch(r'[\dOQ]{1,6}[A-Z]?', re.sub(r'^\W+|\W+$', '', w['t']))]
    hlo, hhi = max(((-4, 16), (-11, 6)), key=lambda r: sum(x is not None for x in pick(housew, *r)))
    for i, a in enumerate(anchors):
        nxt = anchors[i + 1]['y'] if i + 1 < len(anchors) else 1e9
        same = lambda w, d=7: abs(w['y'] - a['y']) <= d
        date = ' '.join(w['t'] for w in body if same(w) and w['x'] < a['x'] - 5)
        owner = [w for w in body if same(w) and a['x'] + 5 < w['x'] < H - 60]
        # house number: first numeric token near HOUSE column within ~15px below the permit
        cand = sorted((w for w in body if H - 70 <= w['x'] <= H + 60 and hlo <= w['y'] - a['y'] <= hhi),
                      key=lambda w: w['x'])
        cand = [w for w in cand if re.fullmatch(r'[\dOQ]{1,6}[A-Z]?', re.sub(r'^\W+|\W+$', '', w['t']))]
        house = cand[0] if cand else None
        street, unit = [], []
        if house:
            line = sorted((w for w in body if abs(w['y'] - house['y']) <= 6 and house['x'] < w['x'] < V - 40),
                          key=lambda w: w['x'])
            last = house['x'] + house['w']
            tgt = street
            for w in line:
                if w['x'] - last > 35 or (B and w['x'] >= B - 15):
                    tgt = unit
                tgt.append(w['t']); last = w['x'] + w['w']
        v = vy[i]
        nv = vy[i + 1]['y'] if i + 1 < len(anchors) and vy[i + 1] else nxt + 8
        contractor, desc = [], []
        if v:
            contractor = [w['t'] for w in sorted(body, key=lambda w: w['x'])
                          if abs(w['y'] - v['y']) <= 6 and w['x'] > v['x'] + v['w'] - 2]
            desc = [w['t'] for w in sorted(body, key=lambda w: (round(w['y'] / 8), w['x']))
                    if w['x'] >= C - 30 and v['y'] + 8 < w['y'] < nv - 5
                    and not (abs(w['y'] - v['y']) <= 6)]
        rows.append(dict(img=os.path.basename(img), y=round(a['y']), date=date, permit=a['t'],
                         owner=' '.join(w['t'] for w in sorted(owner, key=lambda w: w['x'])),
                         house=house['t'] if house else '', street=' '.join(street), unit=' '.join(unit),
                         valuation=v['t'] if v else '', contractor=' '.join(contractor), desc=' '.join(desc)))
    # description lines sit between this valuation and the next one; trim anything at/after next row
    return rows, dict(img=img, title=title[:200], n=len(rows))


FIELDS = ('date', 'permit', 'owner', 'house', 'street', 'unit', 'valuation', 'contractor', 'desc')


def vote(img):
    """Run the three renders and take each field by majority; 'agree' counts votes for the winner."""
    import collections
    runs = {v: extract(img, v)[0] for v in VARIANTS}
    base_rows, info = extract(img, 'g2') if not runs['g2'] else (runs['g2'], {'img': img})
    info = dict(img=img, n=len(base_rows))
    out = []
    for r in base_rows:
        group = [r] + [min(runs[v], key=lambda o: abs(o['y'] - r['y'])) for v in ('g3', 's3')
                       if runs[v] and min(abs(o['y'] - r['y']) for o in runs[v]) <= 8]
        m = dict(r)
        agree = {}
        for f in FIELDS:
            vs = [v for v in (re.sub(r'\s+', ' ', g[f]).strip(' .,;:|') for g in group) if v]
            if f == 'valuation' and any(int(re.sub(r'\D', '', v) or 0) >= 100000 for v in vs):
                vs = [v for v in vs if int(re.sub(r'\D', '', v) or 0) >= 100000]
            c = collections.Counter(vs)
            if not c:
                m[f] = ''; agree[f] = f'0/{len(group)}'; continue
            val, k = c.most_common(1)[0]
            m[f] = val
            agree[f] = f'{k}/{len(group)}'
        m['agree'] = agree
        out.append(m)
    return out, info


if __name__ == '__main__':
    for img in sys.argv[1:]:
        rows, info = vote(img)
        print(json.dumps(info), file=sys.stderr)
        for r in rows:
            print(json.dumps(r))
