import sys, pypdf
for p in sys.argv[1:]:
    try:
        r = pypdf.PdfReader(p)
        for i, pg in enumerate(r.pages):
            try: t = pg.extract_text() or ''
            except Exception as e: t = f'[err {e}]'
            print(f'=== {p} page {i+1}'); print(t)
    except Exception as e:
        print(f'=== {p} ERROR {e}')
