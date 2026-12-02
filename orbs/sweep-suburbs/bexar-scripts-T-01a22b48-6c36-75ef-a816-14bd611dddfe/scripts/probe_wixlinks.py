import re,html,sys,json
s=open(sys.argv[1],encoding='utf8',errors='ignore').read()
seen=set()
for m in re.finditer(r'((?:https://[0-9a-f-]+\.filesusr\.com|https://www\.cityofchinagrovetx\.gov/_files)/ugd/[0-9a-f_]+\.(?:pdf|docx?|pptx?|xlsx?))',s):
    u=m.group(1)
    if u in seen: continue
    seen.add(u)
    a=s[max(0,m.start()-1500):m.start()]
    b=s[m.end():m.end()+800]
    tb=re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>','|',b)))
    tb=re.sub(r'\|+','|',tb)[:120]
    print(u.split('/ugd/')[1],'||',tb)
