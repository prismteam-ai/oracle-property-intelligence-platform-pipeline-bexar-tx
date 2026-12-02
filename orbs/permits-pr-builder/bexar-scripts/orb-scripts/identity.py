# Published properties present with their CIDs; unchanged ones keep their published PI root.
import csv, json, os, sys, zipfile
H = os.path.expanduser("~")
O = f"{H}/bexar-data/converted/publish/property_improvement"
PI = "bafkreicyzywzwhmguojpi2otgrwsyi37le3u4lnavljbxu76cnrudxaxfu"
pub = {}
for l in open(f"{H}/bexar-data/converted/_work/publish/published-pi/rebuilt/index.jsonl"):
    r = json.loads(l); pub[r["property_cid"]] = r
root = {}
props = set()
for r in csv.DictReader(open(f"{O}/hash.csv")):
    props.add(r["propertyCid"])
    if r["dataGroupCid"] == PI and r["filePath"] == f"{PI}.json":
        root[r["propertyCid"]] = r["dataCid"]
g = set(f[:-4] for f in os.listdir(f"{O}/group") if not f.startswith("n-"))
missing = [p for p in pub if p not in props]
same = sum(1 for p in pub if root.get(p) == pub[p]["pi_root"])
changed = [p for p in pub if root.get(p) != pub[p]["pi_root"]]
# every changed one must be an extended published property: permits strictly more, all published numbers kept
bad = 0
for p in changed:
    with zipfile.ZipFile(f"{O}/group/{p}.zip") as z:
        nums = [json.loads(z.read(n)).get("permit_number") for n in z.namelist() if "/property_improvement_" in n]
    if not (len(nums) > pub[p]["permits"] and nums[:pub[p]["permits"]] == pub[p]["permit_numbers"]):
        bad += 1
print(json.dumps({"output_properties": len(props), "published": len(pub), "published_missing": len(missing),
                  "published_pi_root_unchanged": same, "published_extended": len(changed),
                  "extended_not_a_prefix_append": bad, "published_named_zips_in_group": len(g & set(pub))}))
big = "baguqeerahmttr5clxploirtxv5j3zlqjk2quyck5bat456ehoyak7agwibsa"
with zipfile.ZipFile(f"{O}/group/{big}.zip") as z:
    n = [x for x in z.namelist() if "/property_improvement_" in x]
    print("not_packed property", big, "parcel", pub[big]["parcel_identifier"], "permits", len(n), "published", pub[big]["permits"],
          "json bytes", sum(len(z.read(x)) for x in z.namelist()))
