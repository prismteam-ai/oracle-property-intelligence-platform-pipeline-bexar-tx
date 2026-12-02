import re,html,sys
for f in sys.argv[1:]:
    s=open(f,encoding='utf8',errors='ignore').read()
    print('==',f)
    seen=set()
    for m in re.finditer(r'<a\b[^>]*href="([^"]*ugd/[^"]+)"[^>]*>(.*?)</a>',s,re.S):
        u=m.group(1); t=re.sub(r'<[^>]+>',' ',m.group(2)); t=re.sub(r'\s+',' ',html.unescape(t)).strip()
        if not t:
            pre=re.sub(r'<[^>]+>','|',s[max(0,m.start()-3000):m.start()]); pre=re.sub(r'\s+',' ',html.unescape(pre)); parts=[p.strip() for p in pre.split('|') if p.strip() and not p.strip().startswith(('{','.','@'))]; t='PRE:'+' / '.join(parts[-3:])[:120]
        if (u,t) in seen: continue
        seen.add((u,t)); print(u.split('ugd/')[1][:45],'|',t[:140])
