import sys,re
from pypdf import PdfReader
pat=re.compile(sys.argv[1],re.I)
for f in sys.argv[2:]:
    try: r=PdfReader(f)
    except Exception as e: print(f,"ERR",e); continue
    print("##",f,len(r.pages),"pages")
    for i,p in enumerate(r.pages):
        t=p.extract_text() or ""
        for l in t.splitlines():
            if pat.search(l): print(f"  p{i+1}: {l.strip()[:160]}")
