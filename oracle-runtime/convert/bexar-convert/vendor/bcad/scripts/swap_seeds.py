"""Build transform inputs from captures: swap the account-list seed for the published one.

A capture ZIP holds <id>.json plus the seed records the capture used (parcel.json and
address.json from the BCAD account list). For an account already in Atlas, the transform
must get the published seed records instead (GIS-layer request as provenance), so `hash`
derives the property CID Atlas already carries. Accounts not in Atlas keep the account-list
seed (they are new properties).

The capture is never modified: each input is written to <out>/<id[-3:]>/<id>.zip.

Usage: swap_seeds.py <captures-dir> <published-seeds.jsonl> <out-dir> [--ids <file of ids>]
published-seeds.jsonl comes from ../../merge/published_records.py seeds.
"""
import json, os, sys, zipfile, collections


def load(path):
    out = {}
    with open(path) as f:
        for line in f:
            if line.strip():
                s = json.loads(line)
                out[str(s["parcel_identifier"])] = s
    return out


def swap(capture_zip, out_zip, seed):
    """Copy capture_zip to out_zip, replacing parcel.json/address.json with `seed` if given."""
    rid = os.path.basename(capture_zip)[:-4]
    os.makedirs(os.path.dirname(out_zip) or ".", exist_ok=True)
    tmp = out_zip + ".tmp"
    with zipfile.ZipFile(capture_zip) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n in src.namelist():
            if seed and n == "parcel.json":
                z.writestr(n, json.dumps(seed["parcel"]))
            elif seed and n == "address.json":
                z.writestr(n, json.dumps(seed["address"]))
            else:
                z.writestr(n, src.read(n))
    os.replace(tmp, out_zip)
    return "published" if seed else "account-list"


def main(captures, seeds_path, out, ids=None):
    seeds = load(seeds_path)
    want = set(open(ids).read().split()) if ids else None
    st = collections.Counter()
    for d, _, fs in os.walk(captures):
        for f in fs:
            if not f.endswith(".zip"):
                continue
            rid = f[:-4]
            if want is not None and rid not in want:
                continue
            seed = seeds.get(rid)
            if seed and str(seed["parcel"]["parcel_identifier"]) != rid:
                raise ValueError(f"seed for {rid} names parcel {seed['parcel']['parcel_identifier']}")
            st[swap(os.path.join(d, f), os.path.join(out, rid[-3:].rjust(3, "0"), f), seed)] += 1
    print(json.dumps(dict(st)))


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], a[2], a[a.index("--ids") + 1] if "--ids" in a else None)
