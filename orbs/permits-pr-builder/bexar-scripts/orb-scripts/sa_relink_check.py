"""Independent check of Oracle T-01a22b48's SA relink files against #202+#214 and the held sets.
usage: sa_relink_check.py <in-dir>"""
import json, os, re, sys, collections, random
import pyarrow.parquet as pq
H = os.path.expanduser("~"); IN = sys.argv[1]
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm
A = f"{H}/bexar-data/atlas/county6"; PI = f"{H}/bexar-data/atlas/pi214"
grp = set(pq.read_table(f"{PI}/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
pc = pq.read_table(f"{A}/county_parcel.parquet", columns=["parcel_identifier", "property_cid"]).to_pydict()
cid = dict(zip(pc["parcel_identifier"], pc["property_cid"]))
pi = pq.read_table(f"{PI}/property_improvement.parquet", columns=["permit_number", "request_identifier"])
pub = {str(x).strip() for c in ("permit_number", "request_identifier") for x in pi.column(c).to_pylist() if x}
situs = {}
for line in open(f"{A}/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t"); situs.setdefault(pid, []).append((k, z))
held = set()
for f in (f"{H}/bexar-in/next/units/final/first_permit_property_ids.txt", f"{H}/bexar-in/next/lv2124/out/first_permit_property_ids.txt", "/tmp/bsb_fp.txt"):
    held |= set(open(f).read().split())
held |= {r["bcad_prop_id"] for r in map(json.loads, open(f"{H}/bexar-in/next/ossf/bexar-candidate-ossf-dated.jsonl"))} - grp
fm = {r["link"]["prop_id"] for r in map(json.loads, open(f"{H}/bexar-in/next/fm-occ/in/fm_permit_events_linked.jsonl"))} - grp
def numstreet(k):
    t = addr_norm.norm(re.sub(r"\s+(SAN ANTONIO|TX)(\s.*)?$", "", k)).split()
    return " ".join(t[:2]) if t else ""
res = {}; allfp = set()
for name in ("sa_legacy_rename_relinks", "sa_legacy_pip_relinks_classA", "sa_legacy_pip_relinks_classB", "bexar_swq_permits_linked"):
    rs = [json.loads(l) for l in open(f"{IN}/{name}.jsonl")]
    st = collections.Counter()
    pids = set(); fp = set()
    for r in rs:
        p = str(r.get("parcel_identifier") or r.get("bcad_prop_id"))
        n = str(r.get("permit_number", "")).strip()
        st["rows"] += 1
        if p not in cid: st["not_in_county"] += 1; continue
        if r.get("property_cid") and r["property_cid"] != cid[p]: st["cid_mismatch"] += 1
        if n and n in pub: st["number_already_published"] += 1
        if (p not in grp) != bool(r.get("first_permit_property")): st["fp_flag_disagrees"] += 1
        if "classA" in name:
            legacy = numstreet(r["legacy_street_key_raw"])
            if not any(numstreet(k).split()[:1] == legacy.split()[:1] and addr_norm.norm(k).startswith(addr_norm.norm(r["legacy_street_key_raw"]).split()[0]) and addr_norm.norm(r["legacy_street_key_raw"]) in addr_norm.norm(k) for k, _ in situs.get(p, [])):
                st["situs_not_same_number_street"] += 1
        pids.add(p)
        if p not in grp: fp.add(p)
    res[name] = {**st, "properties": len(pids), "first_permit_vs_214": len(fp), "overlap_held": len(fp & held), "overlap_fm": len(fp & fm), "net_new": len(fp - held - fm - allfp)}
    if name != "sa_legacy_pip_relinks_classB": allfp |= fp
    res[name]["dup_numbers"] = len(rs) - len({str(r.get("permit_number")) for r in rs})
print(json.dumps(res, indent=1))
print("held", len(held), "fm", len(fm), "A+rename+swq net", len(allfp - held - fm))
B = [json.loads(l) for l in open(f"{IN}/sa_legacy_pip_relinks_classB.jsonl")]
Bfp = sorted({str(r["parcel_identifier"]) for r in B if str(r["parcel_identifier"]) not in grp})
print("classB fp net of A/held/fm", len(set(Bfp) - allfp - held - fm))
for p in random.Random(5).sample(Bfp, 12):
    r = next(x for x in B if str(x["parcel_identifier"]) == p)
    print(p, "|", r["legacy_street_key_raw"], r.get("legacy_address", "")[-6:], "| situs", situs.get(p), "| pt", r["address_point"]["address"], "n_points", r["address_point"].get("n_points"))
