"""Oracle option 2: link unmatched SA legacy permits through BuildSA converted-Hansen copies (<seq>-<A/P#>).

Legacy stays the master record: the legacy A/P number is linked to the BCAD property that the Accela copy's
standardized Address reaches with the buildsa/sa-permits situs rules; the Accela copy itself stays dropped.
usage: hansen_bridge.py <out-dir>
"""
import csv, glob, gzip, hashlib, importlib.machinery, importlib.util, json, os, random, re, sys, collections
import pyarrow.parquet as pq

H = os.path.expanduser("~"); OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
A = f"{H}/bexar-data/atlas/county5"
for k, v in {"BEXAR_ATLAS_DIR": A, "BEXAR_SEEDS": f"{A}/published-seeds.jsonl", "BEXAR_SITUS_TSV": f"{A}/situs.tsv",
             "BEXAR_PUBLISHED_PI_DIR": f"{H}/bexar-data/atlas/pi202"}.items():
    os.environ.setdefault(k, v)
T = f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build"
spec = importlib.util.spec_from_loader("bsa_build", importlib.machinery.SourceFileLoader("bsa_build", T))
B = importlib.util.module_from_spec(spec); spec.loader.exec_module(B)
import situs_link  # noqa: E402  (on sys.path via the build module)

# 1. converted-Hansen copies in every receipt-verified Building window we hold
roots = [f"{H}/bexar-in/permits3/x", f"{H}/bexar-in/permits3b/x", f"{H}/bexar-in/part5/buildsa-current-20261127/raw",
         f"{H}/bexar-in/part5/buildsa-hole-2022-10-22_11-07/raw"] + [x for x in os.environ.get("HANSEN_EXTRA_ROOTS", "").split(":") if x]
cp = collections.defaultdict(dict); st = collections.Counter(); seen_csv = set()
for f in sorted(x for r in roots for x in glob.glob(f"{r}/**/Building_*.csv", recursive=True)):
    data = open(f, "rb").read(); h = hashlib.sha256(data).hexdigest()
    if h in seen_csv: continue
    rec = json.load(open(f + ".receipt.json")) if os.path.exists(f + ".receipt.json") else {}
    if rec.get("sha256") not in (None, h):
        st["csv_receipt_mismatch"] += 1; continue
    seen_csv.add(h); st["csv_used"] += 1
    for r in csv.DictReader(data.decode("utf-8-sig").splitlines()):
        n = (r.get("Record Number") or "").strip()
        if B.HANSEN_COPY.match(n):
            cp[n.split("-", 1)[1]][n] = r
print("hansen copies", sum(len(v) for v in cp.values()), "distinct A/P suffixes", len(cp), dict(st), flush=True)

# 2. join to unmatched SA legacy A/P numbers (token-matched excluded); dedupe with part 5 staging
tok = {x.strip() for x in open(f"{H}/bexar-data/tiger/in/sa-legacy-token-matched-ap.txt") if x.strip()}
P = f"{H}/bexar-in/part5"
staged = {r["ap"] for r in map(json.loads, open(f"{P}/relink/x/relinks.jsonl"))}
staged |= {r["ap_number"] for r in map(json.loads, gzip.open(f"{P}/sa-legacy-geo/links-sa-legacy-geo.jsonl.gz", "rt"))}
staged |= tok
grp = set(pq.read_table(f"{H}/bexar-data/atlas/pi202/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
nums = set(pq.read_table(f"{H}/bexar-data/atlas/pi202/property_improvement.parquet", columns=["permit_number"]).column(0).to_pylist())
cty = set(pq.read_table(f"{A}/county_parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
idx = situs_link.SitusIndex(f"{A}/situs.tsv")
c = collections.Counter(); links = []
for r in map(json.loads, gzip.open(f"{H}/bexar-data/tiger/in/sa-legacy-unmatched.jsonl.gz", "rt")):
    ap = r["ap_number"].strip()
    if ap not in cp: continue
    c["joined"] += 1
    if r["token_matched"] or ap in staged: c["already_in_part5"] += 1; continue
    if ap in nums: c["number_in_202"] += 1; continue
    pids, info = set(), []
    for n, row in cp[ap].items():
        s = B.split_address(row.get("Address"))
        if not s: info.append((n, row.get("Address"), "no_address")); continue
        cands, basis, why = idx.link(*s)
        if why is None: pids.add(cands[0]); info.append((n, row.get("Address"), basis))
        else: info.append((n, row.get("Address"), why))
    if len(pids) != 1:
        c["ambiguous_copies" if pids else "copy_not_linked"] += 1
        c.update("copy:" + x[2] for x in info); continue
    pid = pids.pop()
    if pid not in cty: c["no_county_record"] += 1; continue
    c["linked"] += 1
    links.append({"ap_number": ap, "bcad_prop_id": pid, "rule": "sa-legacy-hansen-bridge",
                  "accela": [{"record": n, "address": a, "basis": b} for n, a, b in info],
                  "legacy_address": r["street_key_raw"], "zip": r["zip"], "issue_date": r["issue_date"],
                  "first_permit": pid not in grp})
with gzip.open(f"{OUT}/links-sa-legacy-hansen.jsonl.gz", "wt") as o:
    for x in links: o.write(json.dumps({k: x[k] for k in ("ap_number", "bcad_prop_id", "rule")}) + "\n")
with open(f"{OUT}/links-detail.jsonl", "w") as o:
    for x in links: o.write(json.dumps(x) + "\n")
fp = sorted({x["bcad_prop_id"] for x in links if x["first_permit"]})
open(f"{OUT}/first-permit-prop-ids.txt", "w").write("\n".join(fp) + "\n")
sm = {"counts": dict(c), "permits": len(links), "properties": len({x["bcad_prop_id"] for x in links}), "first_permit": len(fp)}
json.dump(sm, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(sm))
for x in random.Random(188).sample(links, min(20, len(links))):
    print(json.dumps(x))
