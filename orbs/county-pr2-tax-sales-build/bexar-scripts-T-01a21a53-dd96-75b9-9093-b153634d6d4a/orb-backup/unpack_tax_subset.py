"""Write the Tax Office props ZIPs of only the given accounts, byte for byte as unpack_tax_office.py writes them
(~/bexar-data/converted/tax-office/props/<shard>/<id>.zip). For the chunked PR #2 merge, which cannot hold all
745,195 at once on this disk.
usage: unpack_tax_subset.py <dir with tax-office.jsonl.gz.part*> <ids.txt> [<out props dir>]
"""
import glob, gzip, json, os, sys, zipfile

src, ids_path = sys.argv[1:3]
OUT = sys.argv[3] if len(sys.argv) > 3 else os.path.expanduser("~/bexar-data/converted/tax-office/props")
want = set(open(ids_path).read().split())
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
n = 0
for p in sorted(glob.glob(os.path.join(src, "tax-office.jsonl.gz.part*"))):
    with gzip.open(p, "rt") as f:
        for line in f:
            i = line[8:line.index('"', 8)] if line.startswith('{"id": "') else None
            r = None
            if i is None:
                r = json.loads(line); i = str(r["id"])
            if i not in want:
                continue
            r = r or json.loads(line)
            d = os.path.join(OUT, i[-3:].rjust(3, "0"))
            os.makedirs(d, exist_ok=True)
            tmp = os.path.join(d, i + ".zip.tmp")
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                for name in sorted(r["files"]):
                    z.writestr(zipfile.ZipInfo(name, ZIP_TIME), r["files"][name])
            os.replace(tmp, os.path.join(d, i + ".zip"))
            n += 1
print(json.dumps({"written": n, "asked": len(want)}))
