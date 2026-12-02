import sys, re, os
from pypdf import PdfReader
outdir = sys.argv[1]
def walk(res, out):
    xo = res.get("/XObject") if res else None
    if not xo: return
    xo = xo.get_object()
    for n in xo:
        o = xo[n].get_object()
        st = o.get("/Subtype")
        if st == "/Image":
            out.append((n, o))
        elif st == "/Form":
            walk(o.get("/Resources"), out)
for f in sys.argv[2:]:
    r = PdfReader(f)
    for i, p in enumerate(r.pages, 1):
        t = p.extract_text() or ""
        m = re.search(r'(\w+)\s+(\d{4})\s+Permits', t)
        if m:
            out = []; walk(p.get("/Resources"), out)
            info = []
            base = os.path.basename(f)[:-4]
            for k, (n, o) in enumerate(out):
                filt = o.get("/Filter"); w, h = o.get("/Width"), o.get("/Height")
                info.append((n, str(filt), w, h))
                if filt == "/DCTDecode" or filt == ["/DCTDecode"]:
                    open(os.path.join(outdir, f"{base}_p{i}_{k}.jpg"), "wb").write(o.get_data() if False else o._data)
            print(base, "page", i, repr(m.group(0)), "of", len(r.pages), info)
