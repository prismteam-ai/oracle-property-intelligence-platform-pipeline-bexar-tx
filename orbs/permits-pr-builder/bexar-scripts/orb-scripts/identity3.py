# Every published property: present under its property CID; its published permits come first, in order,
# with record CIDs identical to the rebuilt (CID-checked) published ZIP; new permits only appended.
import json, os, re, zipfile, collections, base64, hashlib
H = os.path.expanduser("~")
O = f"{H}/bexar-data/converted2/publish/property_improvement/group"
R = f"{H}/bexar-data/converted/_work/publish/published-pi/rebuilt"
def cid(o):
    b = json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return "b" + base64.b32encode(bytes([1, 0xa9, 2, 0x12, 0x20]) + hashlib.sha256(b).digest()).decode().lower().rstrip("=")
def permits(path):
    with zipfile.ZipFile(path) as z:
        ns = sorted((n for n in z.namelist() if re.search(r"/property_improvement_\d+\.json$", n)), key=lambda n: int(re.findall(r"\d+", n)[-1]))
        recs = [cid(json.loads(z.read(n))) for n in ns]
        seed = {n: cid(json.loads(z.read(n))) for n in z.namelist() if n.split("/")[1] in ("parcel.json", "address.json", "property.json")}
    return recs, seed
st = collections.Counter()
for l in open(f"{R}/index.jsonl"):
    p = json.loads(l)["property_cid"]
    a, sa = permits(f"{R}/props/{p}.zip"); b, sb = permits(f"{O}/{p}.zip")
    if sa != sb: st["seed_or_property_record_changed"] += 1
    if b == a: st["unchanged"] += 1
    elif b[:len(a)] == a and len(b) > len(a): st["extended_append_only"] += 1; st["appended_permits"] += len(b) - len(a)
    else: st["BAD"] += 1
print(dict(st))
