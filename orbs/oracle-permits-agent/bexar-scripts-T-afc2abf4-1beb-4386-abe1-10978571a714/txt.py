import sys,re
from html.parser import HTMLParser
class P(HTMLParser):
    def __init__(s): super().__init__(); s.skip=0; s.out=[]
    def handle_starttag(s,t,a):
        if t in('script','style'): s.skip+=1
        if t=='a':
            h=dict(a).get('href') or ''
            if h.startswith('http'): s.out.append(' [%s] '%h)
    def handle_endtag(s,t):
        if t in('script','style'): s.skip=max(0,s.skip-1)
    def handle_data(s,d):
        if not s.skip: s.out.append(d)
p=P(); p.feed(open(sys.argv[1],errors='ignore').read())
print(re.sub(r'\s+',' ',''.join(p.out)))
