import json, os, sys, zipfile, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/vendor/merge"))
import unpack_chunk as U, merge_county as MC
U.load(sys.argv[1]); props = U.read_csv(sys.argv[2]); CR = sys.argv[3]
n = 0
for pc, g in props.items():
    pid, files = U.property_files(g)
    cz = f"{CR}/{pid[-3:].rjust(3,'0')}/{pid}.zip"
    if not os.path.exists(cz): continue
    src = f"/dev/shm/pr2b/dbg/{pid}"; shutil.rmtree(src, ignore_errors=True); os.makedirs(src)
    for k, o in files.items(): MC._write(f"{src}/{k}", o)
    r = MC.merge_property(src, src + ".o", cz)
    if r["added_unmatched"]:
        deeds = [o for o in files.values() if isinstance(o, dict) and ("instrument_number" in o or "deed_type" in o)]
        print(pid, "unmatched", r["added_unmatched"][:5], "replaced", len(r["replaced"]))
        print(" bcad deeds", [(d.get("instrument_number"), d.get("book"), d.get("volume"), d.get("page")) for d in deeds][:8])
        with zipfile.ZipFile(cz) as z:
            print(" clerk", [(json.loads(z.read(x)).get("instrument_number"), json.loads(z.read(x)).get("volume"), json.loads(z.read(x)).get("page")) for x in z.namelist() if x.startswith("data/deed_")][:8])
        n += 1
    shutil.rmtree(src); shutil.rmtree(src + ".o")
    if n >= 3: break
