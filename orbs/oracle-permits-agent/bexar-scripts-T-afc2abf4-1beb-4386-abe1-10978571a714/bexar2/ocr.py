"""OCR a scanned PDF: ocr.py in.pdf out.txt [dpi]. Renders each page and runs tesseract."""
import sys, subprocess, tempfile, os, pymupdf
src, dst = sys.argv[1], sys.argv[2]
dpi = int(sys.argv[3]) if len(sys.argv) > 3 else 150
d = pymupdf.open(src)
with open(dst, 'w') as out, tempfile.TemporaryDirectory() as td:
    for i, p in enumerate(d):
        t = p.get_text()
        if len(t.strip()) < 50:
            png = os.path.join(td, 'p.png')
            p.get_pixmap(dpi=dpi).save(png)
            t = subprocess.run(['tesseract', png, '-', '--psm', '6'], capture_output=True, text=True).stdout
        out.write(f'=== page {i+1}\n{t}\n'); out.flush()
