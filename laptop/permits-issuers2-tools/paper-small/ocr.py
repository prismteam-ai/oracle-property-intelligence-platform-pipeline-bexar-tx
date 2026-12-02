# usage: ocr.py <pdf> [maxpages] -> prints text per page; uses embedded text if present else macOS Vision OCR
import sys, io, pymupdf
from ocrmac import ocrmac
from PIL import Image
p = sys.argv[1]; mx = int(sys.argv[2]) if len(sys.argv) > 2 else 9999
doc = pymupdf.open(p)
for i, pg in enumerate(doc):
    if i >= mx: break
    t = pg.get_text()
    if len(t.strip()) < 80:
        pix = pg.get_pixmap(dpi=200); im = Image.open(io.BytesIO(pix.tobytes('png')))
        res = ocrmac.OCR(im, recognition_level='accurate').recognize()
        # sort by y (top first) then x
        res.sort(key=lambda r: (-round(r[2][1] + r[2][3], 2), r[2][0]))
        t = '\n'.join(r[0] for r in res); src = 'ocr'
    else: src = 'text'
    print(f'=== page {i+1} [{src}]'); print(t)
