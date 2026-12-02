"""rows.py file.pdf [page]: print words grouped into visual lines (y-sorted) per page."""
import sys, pymupdf
d = pymupdf.open(sys.argv[1])
pages = [int(sys.argv[2]) - 1] if len(sys.argv) > 2 else range(len(d))
for i in pages:
    ws = d[i].get_text('words')
    lines = {}
    for w in ws:
        k = round(w[1] / 4)
        lines.setdefault(k, []).append(w)
    print(f'=== page {i+1}')
    for k in sorted(lines):
        print(' '.join(w[4] for w in sorted(lines[k], key=lambda w: w[0])))
