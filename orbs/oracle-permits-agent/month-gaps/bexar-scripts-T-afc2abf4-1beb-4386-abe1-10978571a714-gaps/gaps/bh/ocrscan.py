"""ocrscan.py in.pdf out.txt [dpi] [first last]: text layer or tesseract per page, parallel."""
import sys, subprocess, tempfile, os, pymupdf
from concurrent.futures import ThreadPoolExecutor
src, dst = sys.argv[1], sys.argv[2]
dpi = int(sys.argv[3]) if len(sys.argv) > 3 else 150
d = pymupdf.open(src)
lo = int(sys.argv[4]) if len(sys.argv) > 4 else 1
hi = int(sys.argv[5]) if len(sys.argv) > 5 else len(d)
td = tempfile.mkdtemp()
jobs = {}
texts = {}
for i in range(lo - 1, hi):
    p = d[i]
    t = p.get_text()
    if len(t.strip()) < 50:
        png = os.path.join(td, f'p{i}.png')
        p.get_pixmap(dpi=dpi).save(png)
        jobs[i] = png
    else:
        texts[i] = t
def ocr(item):
    i, png = item
    r = subprocess.run(['tesseract', png, '-', '--psm', '6'], capture_output=True, text=True).stdout
    os.remove(png)
    return i, r
with ThreadPoolExecutor(os.cpu_count() or 4) as ex:
    for i, r in ex.map(ocr, jobs.items()):
        texts[i] = r
with open(dst, 'w') as out:
    for i in sorted(texts):
        out.write(f'=== page {i+1}\n{texts[i]}\n')
os.rmdir(td)
print(f'pages {lo}-{hi} ocr={len(jobs)}')
