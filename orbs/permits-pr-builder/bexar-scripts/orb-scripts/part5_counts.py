"""Part 5 running total of first-permit properties against #202's group (staged sets only)."""
import csv, gzip, json, os, collections, pyarrow.parquet as pq
H = os.path.expanduser("~"); N = 752257; P = f"{H}/bexar-in/part5"
grp = set(pq.read_table(f"{H}/bexar-data/atlas/pi202/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
nums = set(pq.read_table(f"{H}/bexar-data/atlas/pi202/property_improvement.parquet", columns=["permit_number"]).column(0).to_pylist())
cty = set(pq.read_table(f"{H}/bexar-data/atlas/county5/county_parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())

sets = {
    "relink (T-01a218fb)": [(r["ap"], r["new_pid"]) for r in map(json.loads, open(f"{P}/relink/x/relinks.jsonl"))],
    "leon-valley-older (T-01a2191e)": [(r["ap_number"], r["bcad_prop_id"]) for r in csv.DictReader(open(f"{P}/leon-valley-older/x/links.csv"))],
    "sa-legacy-token (T-01a218fb)": [(r["ap_number"], r["bcad_prop_id"]) for r in map(json.loads, gzip.open(f"{P}/bexar-sa-legacy-token/links-sa-legacy-token.jsonl.gz", "rt"))],
    "sa-legacy-geo (T-01a218fb)": [(r["ap_number"], r["bcad_prop_id"]) for r in map(json.loads, gzip.open(f"{P}/sa-legacy-geo/links-sa-legacy-geo.jsonl.gz", "rt"))],
    "buildsa hole, build rules (T-01a219ef)": [(r["permit_number"], r["pid"]) for r in map(json.loads, open(f"{H}/bexar-data/converted6/_work/buildsa-5/links.jsonl"))],
    "swq stormwater (T-01a2191e)": [(r["permit_number"], r["bcad_prop_id"]) for r in csv.DictReader(open(f"{P}/swq/swq/out/swq-staged-links.csv"))],
    "tceq pst, counted (T-01a21b54)": [(r["property_improvement"]["request_identifier"], r["prop_id"]) for r in map(json.loads, gzip.open(f"{P}/rrc-pst/bexar-rrc-pst-tceq_pst-staged.jsonl.gz", "rt")) if r["counted"]],
    "rrc wells, counted (T-01a21b54)": [(r["property_improvement"]["request_identifier"], r["prop_id"]) for r in map(json.loads, gzip.open(f"{P}/rrc-pst/bexar-rrc-pst-rrc_wellpermit-staged.jsonl.gz", "rt")) if r["counted"]],
}
if True:  # TGR approved 2026-11-28
    sets["tgr gcd wells, counted (T-01a21b54)"] = [(r["property_improvement"]["request_identifier"], r["prop_id"]) for r in map(json.loads, gzip.open(f"{P}/rrc-pst/bexar-rrc-pst-tgr_wellpermit-staged.jsonl.gz", "rt")) if r["counted"]]
if True:  # FOR + OSSF dated approved 2026-11-28
    for n, f in [("fair oaks ranch (T-afc2abf4)", "bexar-candidate-fair-oaks-ranch.jsonl"), ("ossf dated (T-afc2abf4)", "bexar-candidate-ossf-dated.jsonl"), ("fair oaks ranch pass 2 (T-afc2abf4)", "bexar-candidate-fair-oaks-ranch-pass2.jsonl")]:
        sets[n] = [(r["property_improvement"]["request_identifier"], r["bcad_prop_id"]) for r in map(json.loads, open(f"{P}/candidate-afc2abf4/{f}"))]
NS = {"relink (T-01a218fb)": "sa", "sa-legacy-geo (T-01a218fb)": "sa", "sa-legacy-token (T-01a218fb)": "sa", "tiger (this thread)": "sa"}
extra = os.environ.get("EXTRA_LINKS")  # optional jsonl {ap_number,bcad_prop_id}
if extra:
    sets["tiger (this thread)"] = [(r["ap_number"], r["bcad_prop_id"]) for r in map(json.loads, open(extra))]
allf, allp, seen = set(), set(), set()
for name, rows in sets.items():
    st = collections.Counter(); ok = []
    for ap, pid in rows:
        ap, pid = str(ap).strip(), str(pid).strip()
        if pid not in cty: st["no_county_record"] += 1; continue
        k = (NS.get(name, name), ap)
        if k in seen: st["dup_across_sets"] += 1; continue
        seen.add(k); ok.append((ap, pid))
        if NS.get(name) == "sa" and ap in nums: st["number_in_202"] += 1
    p = {pid for _, pid in ok}; f = p - grp - allf
    print(f"{name}: {len(ok)} permits, {len(p)} properties, {len(p - grp)} first-permit ({len(f)} new to part 5) {dict(st)}")
    allf |= p - grp; allp |= p
g = len(allf)
if os.environ.get("FP_OUT"): open(os.environ["FP_OUT"], "w").write("\n".join(sorted(allf, key=int)) + "\n")
print(f"part 5 running total: {g} first-permit properties (+{g / N * 100:.2f} points); {len(allp)} properties touched; gate 7,523 {'PASS' if g >= 7523 else 'below'}; after {len(grp) + g} ({(len(grp) + g) / N * 100:.2f}%)")
