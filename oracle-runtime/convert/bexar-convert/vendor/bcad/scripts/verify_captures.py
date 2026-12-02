"""Check every capture ZIP opens and meets the readiness rule; with --remove, delete bad ones
(the capture then redoes them). Usage: verify_captures.py <captures-dir> [--remove]"""
import json, os, sys, zipfile
bad, ok = [], 0
root = sys.argv[1]
for d, _, fs in os.walk(root):
    for f in fs:
        p = os.path.join(d, f)
        if not f.endswith(".zip"):
            bad.append((p, "not a zip name")); continue
        rid = f[:-4]
        try:
            with zipfile.ZipFile(p) as z:
                if z.testzip() is not None: raise ValueError("crc")
                doc = json.loads(z.read(f"{rid}.json"))
                names = set(z.namelist())
            years = [int(k[7:]) for k in doc if k.startswith("detail_")]
            assert years and {"parcel.json", "address.json"} <= names
            for y in years:
                r = doc[f"detail_{y}"]["response"]
                assert str(r["PropertyId"]) == rid and r["Values"]["Year"] == y and r["RollHistory"]
            assert isinstance(doc["deeds"]["response"], list)
            ok += 1
        except Exception as e:
            bad.append((p, repr(e)[:80]))
print(json.dumps({"ok": ok, "bad": len(bad), "examples": bad[:5]}))
if "--remove" in sys.argv:
    for p, _ in bad: os.remove(p)
