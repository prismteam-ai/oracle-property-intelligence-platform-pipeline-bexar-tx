# Summarize SmartGov detail captures (read-only): per jurisdiction counts, created/issued date range, record types.
import sys, os, json, gzip, re, html, collections, datetime
D = sys.argv[1]
st = collections.defaultdict(lambda: {"n":0,"created":[], "issued":[], "types":collections.Counter(), "years":collections.Counter()})
def d(s):
    m=re.match(r'(\d+)/(\d+)/(\d{4})', s); return datetime.date(int(m[3]),int(m[1]),int(m[2])) if m else None
for g in os.listdir(D):
    p=os.path.join(D,g)
    try: r=json.load(open(os.path.join(p,"receipt.json")))
    except Exception: continue
    t=gzip.open(os.path.join(p,"detail.html.gz"),"rt",errors="replace").read()
    t=re.sub(r'<script.*?</script>|<style.*?</style>','',t,flags=re.S); t=re.sub(r'<[^>]+>',' ',t); t=re.sub(r'\s+',' ',html.unescape(t))
    s=st[r["jurisdiction"]]; s["n"]+=1
    m=re.search(r'Public Portal Sign Up or Log In (.*?) (?:Building Department|Planning|Code|Fire|Public Works|Engineering|[A-Z][a-z]+ Department)',t)
    s["types"][m[1] if m else "?"]+=1
    for k in ("created","issued"):
        m=re.search(r'%s (\d+/\d+/\d{4})'%k.capitalize(),t)
        if m and d(m[1]): s[k].append(d(m[1]))
    c=s["created"][-1] if s["created"] else None
    if c: s["years"][c.year]+=1
for j,s in st.items():
    print(j, "records",s["n"], "created",min(s["created"]),max(s["created"]),"(n=%d)"%len(s["created"]), "issued",min(s["issued"]) if s["issued"] else None, max(s["issued"]) if s["issued"] else None,"(n=%d)"%len(s["issued"]))
    print("  created by year", dict(sorted(s["years"].items())))
    print("  types", s["types"].most_common(40))
