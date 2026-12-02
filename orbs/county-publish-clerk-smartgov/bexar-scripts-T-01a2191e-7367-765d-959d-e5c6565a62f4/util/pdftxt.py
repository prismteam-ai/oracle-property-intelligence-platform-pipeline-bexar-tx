import sys
from pypdf import PdfReader
r=PdfReader(sys.argv[1])
with open(sys.argv[2],'w') as f:
    for i,p in enumerate(r.pages):
        try: t=p.extract_text() or ''
        except Exception as e: t=f'ERR {e}'
        f.write(f'\n=====PAGE {i+1}\n'+t)
