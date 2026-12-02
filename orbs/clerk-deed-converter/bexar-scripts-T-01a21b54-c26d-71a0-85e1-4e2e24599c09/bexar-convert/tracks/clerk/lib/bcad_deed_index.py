#!/usr/bin/env python3
"""Extract BCAD property-deed-history rows from BCAD capture tars into a compact JSONL index.

Streams a tar (a file path, or "-" for stdin so split parts can be piped in order), opens
each bexar-data/bcad/captures/**/<prop_id>.zip in memory, reads only <prop_id>.json["deeds"],
and writes one JSON line per property:

  {"prop_id": "...", "source": "<label>", "member": "<tar member>", "mtime": <epoch>,
   "source_http_request": {...}, "status": "ok|no_deeds_key|bad_zip|bad_json|non_list",
   "deeds": [{"seq_num", "deed_num", "deed_book_id", "deed_book_page", "deed_dt", "date",
              "deed_type_cd"}]}

Zips are never written to disk. Usage: bcad_deed_index.py <tar|-> <label> <out.jsonl> [workers]
"""
import io
import json
import sys
import tarfile
import zipfile
from concurrent.futures import ProcessPoolExecutor


def clean(v):
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def iso(dt):
    dt = clean(dt)
    if not dt:
        return None
    parts = dt.split()[0].split("/")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        m, d, y = parts
        return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"
    return None


def extract(args):
    member, mtime, label, data = args
    prop = member.rsplit("/", 1)[-1][:-4]
    rec = {"prop_id": prop, "source": label, "member": member, "mtime": mtime}
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
        name = f"{prop}.json"
        if name not in zf.namelist():
            cands = [n for n in zf.namelist() if n.endswith(".json") and n not in ("address.json", "parcel.json")]
            if not cands:
                rec["status"] = "bad_zip"
                return json.dumps(rec)
            name = cands[0]
        doc = json.loads(zf.read(name))
    except zipfile.BadZipFile:
        rec["status"] = "bad_zip"
        return json.dumps(rec)
    except ValueError:
        rec["status"] = "bad_json"
        return json.dumps(rec)
    deeds = doc.get("deeds") if isinstance(doc, dict) else None
    if not isinstance(deeds, dict):
        rec["status"] = "no_deeds_key"
        return json.dumps(rec)
    rec["source_http_request"] = deeds.get("source_http_request")
    resp = deeds.get("response")
    if not isinstance(resp, list):
        rec["status"] = "non_list"
        rec["deeds"] = []
        return json.dumps(rec)
    rows = []
    for r in resp:
        if not isinstance(r, dict):
            continue
        rows.append({
            "seq_num": r.get("seq_num"),
            "deed_num": clean(r.get("deed_num")),
            "deed_book_id": clean(r.get("deed_book_id")),
            "deed_book_page": clean(r.get("deed_book_page")),
            "deed_dt": clean(r.get("deed_dt")),
            "date": iso(r.get("deed_dt")),
            "deed_type_cd": clean(r.get("deed_type_cd")),
        })
    rec["status"] = "ok"
    rec["deeds"] = rows
    return json.dumps(rec)


def members(src, label):
    fobj = sys.stdin.buffer if src == "-" else open(src, "rb")
    with tarfile.open(fileobj=fobj, mode="r|") as tf:
        for m in tf:
            if m.isfile() and m.name.endswith(".zip") and "/captures/" in m.name:
                yield (m.name, int(m.mtime), label, tf.extractfile(m).read())


def main():
    src, label, out = sys.argv[1:4]
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    n = 0
    with open(out, "w") as fh:
        if workers <= 1:
            for a in members(src, label):
                fh.write(extract(a) + "\n")
                n += 1
        else:
            with ProcessPoolExecutor(workers) as ex:
                for line in ex.map(extract, members(src, label), chunksize=256):
                    fh.write(line + "\n")
                    n += 1
    print(f"{label}\t{n}", file=sys.stderr)


if __name__ == "__main__":
    main()
