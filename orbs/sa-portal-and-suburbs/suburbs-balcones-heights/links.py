import sys, re, html, json
from html.parser import HTMLParser
from urllib.parse import urljoin

class P(HTMLParser):
    def __init__(s, base):
        super().__init__(); s.base = base; s.cur = None; s.out = []; s.ctx = []
    def handle_starttag(s, t, a):
        if t == 'a':
            h = dict(a).get('href')
            if h: s.cur = [urljoin(s.base, h), '']
    def handle_data(s, d):
        if s.cur is not None: s.cur[1] += d
        elif d.strip(): s.ctx.append(d.strip()); s.ctx = s.ctx[-3:]
    def handle_endtag(s, t):
        if t == 'a' and s.cur:
            s.out.append((s.cur[0], ' '.join(s.cur[1].split()), ' / '.join(s.ctx))); s.cur = None

res = []
for f in sys.argv[1:]:
    p = P('https://bhtx.gov/government/city_council/agendas_minutes/x.php')
    p.feed(open(f, encoding='utf-8', errors='replace').read())
    for u, t, c in p.out:
        if '.pdf' in u.lower():
            res.append({'page': f.split('/')[-1], 'url': u, 'text': t, 'ctx': c})
print(json.dumps(res, indent=0))
