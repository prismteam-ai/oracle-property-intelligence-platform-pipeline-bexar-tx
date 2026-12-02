import sys, pypdf
r = pypdf.PdfReader(sys.argv[1])
fr = []
def v(text, cm, tm, fd, fs):
    if text.strip():
        x = cm[0] * tm[4] + cm[2] * tm[5] + cm[4]
        y = cm[1] * tm[4] + cm[3] * tm[5] + cm[5]
        fr.append((round(y, 1), round(x, 1), text.strip()))
r.pages[int(sys.argv[2]) - 1].extract_text(visitor_text=v)
for f in sorted(fr, key=lambda a: (-a[0], a[1]))[:int(sys.argv[3])]:
    print(f)
