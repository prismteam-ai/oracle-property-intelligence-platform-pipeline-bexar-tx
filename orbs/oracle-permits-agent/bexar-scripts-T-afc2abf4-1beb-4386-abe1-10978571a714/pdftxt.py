import sys, re, pymupdf
# usage: pdftxt.py file.pdf [pattern]  -> writes file.txt, prints pages, text chars, pages matching pattern
f = sys.argv[1]
pat = re.compile(sys.argv[2] if len(sys.argv) > 2 else r'permit', re.I)
d = pymupdf.open(f)
out = []
hits = []
empty = 0
for i, p in enumerate(d):
    t = p.get_text()
    if len(t.strip()) < 30:
        empty += 1
    out.append(f"=== page {i+1}\n{t}")
    if pat.search(t):
        hits.append(i + 1)
open(f.rsplit('.', 1)[0] + '.txt', 'w').write('\n'.join(out))
print(f"pages={len(d)} textless_pages={empty} hits={hits[:60]}")
