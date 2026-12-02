import sys, pdfplumber
# usage: python -I pdftxt.py in.pdf out.txt  -> writes text with page markers
with pdfplumber.open(sys.argv[1]) as pdf, open(sys.argv[2],'w') as o:
    for i,p in enumerate(pdf.pages):
        o.write(f'\n=====PAGE {i+1}=====\n'); o.write(p.extract_text() or '')
