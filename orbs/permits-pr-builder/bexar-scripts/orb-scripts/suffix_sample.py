"""30 random issued suffix links per MGO city (seed 20261130) with evidence: printed address, zip, BCAD situs of the linked
property, its legal description, and every situs street in the zip that starts with the permit's street name.
usage: suffix_sample.py <city dir>... ; out <city>/sfx/sample30.jsonl"""
import collections, json, os, random, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm  # noqa
cp = pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text"]).to_pydict()
legal = dict(zip(map(str, cp["parcel_identifier"]), cp["property_legal_description_text"]))
zs = collections.defaultdict(set); situs = collections.defaultdict(list)
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t"); situs[pid].append(f"{k}|{z}")
    if z: zs[z].add(" ".join(addr_norm._tokens(k)[1:]))
for d in sys.argv[1:]:
    L = [json.loads(l) for l in open(f"{d}/sfx/links.jsonl")]
    L = [x for x in L if x["rule"] == "situs_suffix_omitted_unique" and x["status_class"] == "issued"]
    rng = random.Random(20261130); pick = rng.sample(L, min(30, len(L)))
    with open(f"{d}/sfx/sample30.jsonl", "w") as f:
        for x in pick:
            name = " ".join(addr_norm._tokens(x["address"].upper().replace(",", " "))[1:])
            f.write(json.dumps({"n": x["permit_number"], "address": x["address"], "zip": x["zip"], "pid": x["bcad_prop_id"],
                                "first_permit": x["first_permit"], "situs": situs[x["bcad_prop_id"]], "legal": legal.get(x["bcad_prop_id"]),
                                "zip_streets_like": sorted(s for s in zs.get(x["zip"], ()) if s.startswith(name.split()[0]) )[:6]}) + "\n")
    print(d, len(L), len(pick))
