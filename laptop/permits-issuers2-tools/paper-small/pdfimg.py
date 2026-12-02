import sys, os, pypdf
p, out = sys.argv[1], sys.argv[2]; pages = [int(x) for x in sys.argv[3].split(',')] if len(sys.argv) > 3 else None
os.makedirs(out, exist_ok=True); r = pypdf.PdfReader(p)
for i, pg in enumerate(r.pages):
    if pages and (i+1) not in pages: continue
    for j, im in enumerate(pg.images):
        fn = os.path.join(out, f'p{i+1:03d}_{j}{os.path.splitext(im.name)[1] or ".png"}')
        open(fn, 'wb').write(im.data); print(fn, len(im.data))
