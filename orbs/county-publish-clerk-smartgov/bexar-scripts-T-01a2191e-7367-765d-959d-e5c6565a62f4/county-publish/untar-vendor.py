# Extract code/oracle-bexar-convert/bexar-convert/vendor/ from the concatenated county-build tar,
# adding u+w to every mode (the tar stores read-only dirs, which blocks GNU tar).
import os, sys, tarfile
parts = sorted(p for p in os.listdir(sys.argv[1]) if '.part' in p)
class Cat:
    def __init__(s, fs): s.fs = [open(os.path.join(sys.argv[1], f), 'rb') for f in fs]; s.i = 0
    def read(s, n=-1):
        out = b''
        while s.i < len(s.fs) and (n < 0 or len(out) < n):
            b = s.fs[s.i].read(-1 if n < 0 else n - len(out))
            if not b: s.i += 1
            out += b
        return out
pre = 'code/oracle-bexar-convert/bexar-convert/vendor/'
def flt(m, path):
    m = tarfile.data_filter(m, path)
    return m.replace(mode=(m.mode or 0o644) | (0o700 if m.isdir() else 0o600), deep=False)
n = 0
with tarfile.open(fileobj=Cat(parts), mode='r|') as t:
    for m in t:
        if m.name.startswith(pre) and not os.path.basename(m.name).startswith('._'):
            t.extract(m, os.path.expanduser('~'), filter=flt); n += 1
print('extracted', n)
