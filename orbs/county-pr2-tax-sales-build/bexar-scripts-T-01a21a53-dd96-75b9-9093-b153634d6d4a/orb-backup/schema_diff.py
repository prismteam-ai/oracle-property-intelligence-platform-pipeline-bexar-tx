"""Diff every class/relationship schema linked by the old and new Seed+County data-group schemas (recursively by
relationship cid), reporting removed/required/type changes vs. pure additions. usage: schema_diff.py <dir>"""
import json, os, sys, urllib.request
D = sys.argv[1]; os.makedirs(D + "/s", exist_ok=True)
old_sc = os.path.expanduser("~/gapfill/sc")
def load(c):
    for p in (f"{old_sc}/{c}.json", f"{D}/s/{c}.json"):
        if os.path.exists(p): return json.load(open(p))
    b = urllib.request.urlopen(f"https://ipfs.filebase.io/ipfs/{c}", timeout=60).read(); open(f"{D}/s/{c}.json", "wb").write(b); return json.loads(b)
def cids(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == "cid" and isinstance(v, str): yield v
            else: yield from cids(v)
    elif isinstance(o, list):
        for v in o: yield from cids(v)
def cmp(a, b, path, out):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in a.keys() - b.keys(): out.append(("REMOVED", path + "/" + k))
        for k in b.keys() - a.keys(): out.append(("added", path + "/" + k))
        for k in a.keys() & b.keys():
            if k == "cid": continue
            if k == "required":
                if set(b[k]) - set(a[k]): out.append(("REQUIRED+", path, sorted(set(b[k]) - set(a[k]))))
                if set(a[k]) - set(b[k]): out.append(("required-", path, sorted(set(a[k]) - set(b[k]))))
            elif k == "enum" and isinstance(a[k], list) and isinstance(b[k], list):
                if set(map(json.dumps, a[k])) - set(map(json.dumps, b[k])): out.append(("ENUM-REMOVED", path, sorted(set(map(json.dumps, a[k])) - set(map(json.dumps, b[k])))[:8]))
                if set(map(json.dumps, b[k])) - set(map(json.dumps, a[k])): out.append(("enum+", path, len(set(map(json.dumps, b[k])) - set(map(json.dumps, a[k])))))
            else: cmp(a[k], b[k], path + "/" + k, out)
    elif a != b: out.append(("CHANGED", path, json.dumps(a)[:80], json.dumps(b)[:80]))
def walk(o, n, seen, title_map):
    for c_old, c_new in zip(cids(o), cids(n)):
        if (c_old, c_new) in seen: continue
        seen.add((c_old, c_new)); a, b = load(c_old), load(c_new)
        title_map.append((a.get("title"), c_old, c_new, a, b)); walk(a, b, seen, title_map)
res = []
for old, new in (("bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu", "bafkreie6gaath3j4a74vq3hrdmsye52lx5tcbgb4tebzggiu7pmpbabpoa"),
                 ("bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq", "bafkreia6qna23xtzk4ytq5yss4hp6qzoztcpebfqynncc7r2ew4rynq36y")):
    a, b = load(old), load(new); assert sorted(a["properties"]["relationships"]["properties"]) == sorted(b["properties"]["relationships"]["properties"])
    tm = []; walk(a, b, set(), tm)
    for t, co, cn, x, y in tm:
        out = []; cmp(x, y, "", out)
        if out: res.append((t, co[:16], cn[:16], out))
sev = [r for r in res if any(o[0].isupper() and o[0] not in ("added",) for o in r[3])]
for t, co, cn, out in res: print(t, co, "->", cn, [o for o in out][:6])
print("BREAKING-ish:", [(r[0], [o for o in r[3] if o[0].isupper()]) for r in sev])
