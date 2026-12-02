import sys
from pypdf import PdfReader
r=PdfReader(sys.argv[1]); print("## pages",len(r.pages))
for i,pg in enumerate(r.pages):
    print(f"--- page {i+1}"); print(pg.extract_text() or "")
