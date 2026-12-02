import sys, os, zlib, struct
from pypdf import PdfReader
def png(path, w, h, ctype, rows):
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    raw = b"".join(b"\x00" + r for r in rows)
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ctype, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
f, pageno, name, out = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
p = PdfReader(f).pages[pageno - 1]
o = p["/Resources"]["/XObject"][name].get_object()
w, h, cs, bpc = o["/Width"], o["/Height"], o.get("/ColorSpace"), o.get("/BitsPerComponent")
cs = cs.get_object() if hasattr(cs, "get_object") else cs
d = o.get_data()
n = len(d) // (w * h)
print(f, name, w, h, cs if not isinstance(cs, list) else cs[0], bpc, "comps", n, "smask", "/SMask" in o)
ctype = {1: 0, 3: 2, 4: None}[n]
if n == 4:  # CMYK -> RGB
    rows = []
    for y in range(h):
        r = bytearray()
        for x in range(w):
            c, m, yy, k = d[(y*w+x)*4:(y*w+x)*4+4]
            r += bytes([255-min(255,c+k), 255-min(255,m+k), 255-min(255,yy+k)])
        rows.append(bytes(r))
    ctype = 2
else:
    rows = [d[y*w*n:(y+1)*w*n] for y in range(h)]
png(out, w, h, ctype, rows)
