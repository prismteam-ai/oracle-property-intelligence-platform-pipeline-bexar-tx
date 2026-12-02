"""Pack the orb's BCAD capture zips into independent ~100 MB tars laid out relative to $HOME:
bexar-data/bcad/captures/<last3>/<id>.zip, plus bexar-data/bcad/{receipts,failed}-orb.jsonl in part 000.
Writes <out>/bcad-orb-NNN.tar and <out>/parts.tsv (name, sha256, size)."""
import hashlib, os, sys, tarfile

DATA, OUT = sys.argv[1], sys.argv[2]
LIMIT = 100 * 1000 * 1000
os.makedirs(OUT, exist_ok=True)
files = []
for d in sorted(os.listdir(f"{DATA}/captures")):
    for f in sorted(os.listdir(f"{DATA}/captures/{d}")):
        if f.endswith(".zip"):
            files.append((f"{DATA}/captures/{d}/{f}", f"bexar-data/bcad/captures/{d}/{f}"))
extra = [(f"{DATA}/receipts-orb.jsonl", "bexar-data/bcad/receipts-orb.jsonl"),
         (f"{DATA}/failed-orb.jsonl", "bexar-data/bcad/failed-orb.jsonl")]
items = extra + files
rows, i, n, t, size = [], 0, 0, None, 0


def close():
    t.close()
    p = f"{OUT}/bcad-orb-{n:03d}.tar"
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    rows.append((os.path.basename(p), h.hexdigest(), os.path.getsize(p)))
    print(rows[-1], flush=True)


for src, arc in items:
    sz = 512 + (os.path.getsize(src) + 511) // 512 * 512
    if t is None or (size + sz > LIMIT - 20480 and size > 0):
        if t is not None:
            close(); n += 1
        t = tarfile.open(f"{OUT}/bcad-orb-{n:03d}.tar", "w", format=tarfile.PAX_FORMAT)
        size = 0
    t.add(src, arcname=arc, recursive=False)
    size += sz
close()
with open(f"{OUT}/parts.tsv", "w") as fh:
    fh.write("".join(f"{a}\t{b}\t{c}\n" for a, b, c in rows))
print("zips", len(files), "parts", len(rows))
