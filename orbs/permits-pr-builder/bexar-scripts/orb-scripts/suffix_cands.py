import sys, os
sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib"))
import addr_norm
full = {}
for f, a in addr_norm._table(addr_norm._PRIMARY).items(): full.setdefault(a, set()).add(f)
def ed(a, b):
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        p, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (x != y))
    return d[-1]
for line in open(sys.argv[1]):
    p, b, n, ex = line.rstrip("\n").split("\t")
    if p in addr_norm.SUFFIXES: continue
    words = full.get(b, set()) | {b}
    close = any(w.startswith(p) or ed(p, w) <= max(1, len(w) // 4) or (p[0] == w[0] and all(c in w for c in p) and len(p) >= 2) for w in words)
    if close: print(p, b, n, ex[:150], sep="\t")
