#!/usr/bin/env python3
"""Names on each BCAD property, for owner-name precision checks: 2026 owner FullName, UDI owners, DBA names,
and every grantor/grantee in the property's deed history. Streams a BCAD capture tar (path or "-").
Usage: bcad_names.py <tar|-> <out.jsonl> [workers]"""
import io, json, os, sys, zipfile
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, "/home/user/code/oracle-bexar-convert/bexar-convert/tracks/clerk/lib")
from bcad_deed_index import members  # noqa: E402


def extract(a):
    member, _m, _l, data = a
    pid = member.rsplit("/", 1)[-1][:-4]
    z = zipfile.ZipFile(io.BytesIO(data))
    doc = json.loads(z.read(f"{pid}.json"))
    names = set()
    det = (doc.get("detail_2026") or {}).get("response") or {}
    if isinstance(det, dict):
        o = det.get("Owner") or {}
        names.add(o.get("FullName"))
        for u in det.get("UdiOwners") or []:
            names.add(u.get("FullName") or u.get("OwnerName"))
        names.update([det.get("DbaName"), det.get("AltDbaName")])
    for d in ((doc.get("deeds") or {}).get("response") or []):
        if isinstance(d, dict):
            names.update([d.get("grantor"), d.get("grantee")])
    return json.dumps({"prop_id": pid, "names": sorted(n.strip() for n in names if isinstance(n, str) and n.strip())})


if __name__ == "__main__":
    src, out = sys.argv[1:3]
    w = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    with open(out, "w") as fh, ProcessPoolExecutor(w) as ex:
        for l in ex.map(extract, members(src, "names"), chunksize=256):
            fh.write(l + "\n")
