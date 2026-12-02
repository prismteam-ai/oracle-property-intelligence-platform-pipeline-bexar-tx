import sys, io, pymupdf
from ocrmac import ocrmac
from PIL import Image
d = pymupdf.open(sys.argv[1]); pages = [int(x) for x in sys.argv[2].split(',')]
for n in pages:
    pg = d[n-1]; t = pg.get_text()
    if len(t.strip()) < 80:
        im = Image.open(io.BytesIO(pg.get_pixmap(dpi=200).tobytes('png')))
        res = ocrmac.OCR(im, recognition_level='accurate').recognize(); res.sort(key=lambda r: (-round(r[2][1]+r[2][3],2), r[2][0])); t = '\n'.join(r[0] for r in res)
    print(f'=== page {n}'); print(t)
