"""Lay out the converted Tax Office transfer the way runner/convert.py writes the tax-office track, so the merge reads
it like any other track:
  ~/bexar-data/converted/tax-office/props/<shard>/<id>.zip   data/*.json of one property
  ~/bexar-data/converted/tax-office/ledger.jsonl             the transferred ledger (one line per finished item)
Inputs: the tax-office.jsonl.gz.part* files (lines {"id", "files": {"data/<name>.json": "<json text>"}}) and
tax-office-ledger.jsonl.gz. Stops when a record has no `valid` ledger line, a `valid` line has no record, an id
repeats, or a record's tax years differ from its ledger line.
usage: unpack_tax_office.py <dir with the parts and ledger>
"""
import concurrent.futures as cf, glob, gzip, json, os, re, sys, zipfile

src = sys.argv[1]
H = os.path.expanduser("~/bexar-data/converted/tax-office")
ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def shard(i):
    return i[-3:].rjust(3, "0")


def one_part(p):
    ids, bad = {}, []
    with gzip.open(p, "rt") as f:
        for line in f:
            r = json.loads(line)
            i = str(r["id"])
            years = sorted(int(n[9:13]) for n in r["files"] if re.fullmatch(r"data/tax_\d{4}\.json", n))
            d = os.path.join(H, "props", shard(i))
            os.makedirs(d, exist_ok=True)
            tmp = os.path.join(d, i + ".zip.tmp")
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                for n in sorted(r["files"]):
                    json.loads(r["files"][n])  # every file must be JSON
                    z.writestr(zipfile.ZipInfo(n, ZIP_TIME), r["files"][n])
            os.replace(tmp, os.path.join(d, i + ".zip"))
            if i in ids:
                bad.append(f"{i} repeated in {p}")
            ids[i] = years
    return ids, bad


led = {}
with gzip.open(os.path.join(src, "tax-office-ledger.jsonl.gz"), "rt") as f:
    led_lines = f.read().splitlines()
for l in led_lines:
    r = json.loads(l)
    led[str(r["id"])] = r
parts = sorted(glob.glob(os.path.join(src, "tax-office.jsonl.gz.part*")))
got, bad = {}, []
with cf.ProcessPoolExecutor(min(16, len(parts))) as ex:
    for ids, b in ex.map(one_part, parts):
        bad += b
        for i in ids:
            if i in got:
                bad.append(f"{i} in two parts")
        got.update(ids)
valid = {i for i, r in led.items() if r["status"] == "valid"}
bad += [f"{i}: record without a valid ledger line" for i in sorted(set(got) - valid)][:20]
bad += [f"{i}: valid ledger line without a record" for i in sorted(valid - set(got))][:20]
bad += [f"{i}: years {got[i]} != ledger {led[i].get('tax_years')}" for i in sorted(set(got) & valid)
        if got[i] != sorted(led[i].get("tax_years") or [])][:20]
with open(os.path.join(H, "ledger.jsonl"), "w") as f:
    f.write("\n".join(led_lines) + "\n")
rep = {"parts": len(parts), "records": len(got), "ledger_lines": len(led_lines), "ledger_valid": len(valid),
       "with_tax_years": sum(1 for y in got.values() if y), "tax_years": sum(len(y) for y in got.values()),
       "problems": bad[:60], "problem_count": len(bad)}
json.dump(rep, open(os.path.join(H, "unpack-report.json"), "w"), indent=1)
print(json.dumps(rep))
sys.exit(1 if bad else 0)
