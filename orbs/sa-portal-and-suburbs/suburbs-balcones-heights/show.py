import sys, pypdf
r = pypdf.PdfReader(sys.argv[1])
mode = sys.argv[2]
for p in sys.argv[3:]:
    t = r.pages[int(p) - 1].extract_text(extraction_mode=mode) if mode == 'layout' else r.pages[int(p) - 1].extract_text()
    print('=== page', p, 'chars', len(t))
    print(t[:int(4000)])
