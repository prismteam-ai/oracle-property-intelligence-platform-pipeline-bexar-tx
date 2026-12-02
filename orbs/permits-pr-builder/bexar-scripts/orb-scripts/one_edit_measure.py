"""Measure the 'street one edit off' rule (Atlas #241) on SA legacy + BuildSA rows still unlinked. Measurement only.
Rule: permit number+zip equal a situs number+zip, the normalized street differs from that situs street by exactly one
character edit (insert/delete/substitute), exactly one such street and one parcel; excluded when the permit's own street
already exists in that zip (ELM vs ELK).  usage: one_edit_measure.py <out-dir>"""
import collections, json, os, random, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm  # noqa: E402
N = f"{H}/bexar-in/next"

at = collections.defaultdict(lambda: collections.defaultdict(set))  # (num, zip) -> street -> pids
zip_streets = collections.defaultdict(set); situs_of = {}
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t")
    t = addr_norm.norm(k).split()
    if len(t) < 2 or not t[0][0].isdigit() or not z: continue
    st = " ".join(t[1:]); at[(t[0], z)][st].add(pid); zip_streets[z].add(st); situs_of.setdefault(pid, f"{k}|{z}")

def lev1(a, b):
    if a == b or abs(len(a) - len(b)) > 1: return False
    if len(a) == len(b): return sum(x != y for x, y in zip(a, b)) == 1
    if len(a) > len(b): a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]: i += 1
    return a[i:] == b[i + 1:]

def rule(key, z):
    t = addr_norm.norm(key or "").split()
    if len(t) < 2 or not t[0][0].isdigit() or not z: return None, "no_number_or_zip"
    st = " ".join(t[1:])
    if st in zip_streets[z]: return None, "street_exists_in_zip"
    c = {s: p for s, p in at.get((t[0], z), {}).items() if lev1(st, s)}
    if not c: return None, "no_one_edit_situs"
    if len(c) > 1: return None, "several_one_edit_streets"
    (s, p), = c.items()
    if len(p) != 1: return None, "street_on_several_parcels"
    return next(iter(p)), "one_edit:" + s

pi = pq.read_table(f"{H}/bexar-data/atlas/pi236/property_improvement.parquet", columns=["permit_number", "request_identifier"])
pub = {str(x).strip() for c in pi.column_names for x in pi.column(c).to_pylist() if x}
grp = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/pi236/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
p7 = set()
for f in ("mgo-leonvalley/sfx", "mgo-olmospark-redo/sfx", "mgo-cibolo/sfx"):
    p7 |= set(open(f"{N}/{f}/first_permit_issued.txt").read().split())
p7 |= set(json.load(open(f"{N}/lytle/out/summary.json"))["first_permit_issued"])
held = set()
for root, _, fs in os.walk(N):
    if "/reg" in root or "unt-sa" in root: continue
    for f in fs:
        if f.startswith("first_permit") and f.endswith(".txt"): held |= set(open(os.path.join(root, f)).read().split())

rng = random.Random(20261130); rep = {}
# 1a. holdout: main-linker links of published SA permits, one random edit injected into the street
L = [json.loads(l) for l in open(f"{H}/bexar-data/converted/_work/sa-permits/links.jsonl")]
L = [x for x in L if x["permit_number"] in pub and x.get("zip")]
c = collections.Counter(); diff_ex = []
for x in rng.sample(L, 50000):
    t = addr_norm.norm(x["key"]).split()
    if len(t) < 2: c["skip"] += 1; continue
    st = " ".join(t[1:]); i = rng.randrange(len(st)); op = rng.choice("sid"); ch = rng.choice("ABCDEFGHIJKLMNOPRSTUVWY")
    s2 = st[:i] + ch + st[i + 1:] if op == "s" else st[:i] + ch + st[i:] if op == "i" else st[:i] + st[i + 1:]
    if s2 == st or not s2.strip(): c["skip"] += 1; continue
    p, why = rule(t[0] + " " + s2, x["zip"])
    if p is None: c["nolink:" + why] += 1
    elif p == str(x["pid"]): c["same"] += 1
    else:
        c["different"] += 1
        if len(diff_ex) < 15: diff_ex.append([x["key"], s2, x["zip"], x["pid"], p, situs_of.get(p)])
rep["holdout_injected"] = dict(c); rep["holdout_injected_different_examples"] = diff_ex
# 1b. real near misses: rows the full linker left unlinked that part 4-6 linked by independent evidence
#     (point-in-parcel class A, street rename, units, suffix-omitted) -> does the one-edit rule pick the same parcel?
indep = {}
for f in ("converted9/_work/links-part6-sa.jsonl",):
    for l in open(f"{H}/bexar-data/{f}"):
        r = json.loads(l); indep[r["ap_number"]] = (r["bcad_prop_id"], r["rule"])
c = collections.Counter(); ex = []
unl_sa = [json.loads(l) for l in open(f"{H}/bexar-data/converted/_work/sa-permits/unlinked.jsonl")]
for r in unl_sa:
    if r["permit_number"] in indep and r["reason"] == "unmatched":
        p, why = rule(r["key"], r["zip"])
        tp, tr = indep[r["permit_number"]]
        if p is None: c["nolink"] += 1; continue
        k = "same" if p == str(tp) else "different"; c[k] += 1; c[f"{k}:{tr.split(':')[0]}"] += 1
        if k == "different" and len(ex) < 15: ex.append([r["key"], r["zip"], tp, tr, situs_of.get(str(tp)), p, situs_of.get(p)])
rep["real_near_miss_vs_part6_relinks"] = dict(c); rep["real_near_miss_different_examples"] = ex
# 1c. real near misses among the main linker's own published links: printed street one edit from the linked situs street
c = collections.Counter()
for x in L:
    t = addr_norm.norm(x["key"]).split(); sit = situs_of.get(str(x["pid"]), "|").split("|")
    st2 = addr_norm.norm(sit[0]).split()
    if len(t) < 2 or len(st2) < 2 or t[0] != st2[0]: continue
    if lev1(" ".join(t[1:]), " ".join(st2[1:])):
        p, why = rule(x["key"], x["zip"])
        c["pairs"] += 1; c["same" if p == str(x["pid"]) else ("different" if p else "nolink:" + why)] += 1
rep["real_near_miss_in_published_links"] = dict(c)

# 2. still-unlinked rows
cand = []; c = collections.Counter()
srcs = [("sa-legacy", unl_sa), ("buildsa", [json.loads(l) for l in open(f"{H}/bexar-data/converted6/_work/buildsa-p5/unlinked.jsonl")])]
for name, rows in srcs:
    for r in rows:
        if r["permit_number"] in pub: c[f"{name}:published_since"] += 1; continue
        c[f"{name}:still_unlinked"] += 1
        if r["reason"] != "unmatched": c[f"{name}:not_unmatched:{r['reason']}"] += 1; continue
        p, why = rule(r.get("key"), r.get("zip"))
        c[f"{name}:{why.split(':')[0]}"] += 1
        if p: cand.append({"src": name, "permit_number": r["permit_number"], "key": r["key"], "zip": r["zip"], "pid": p,
                           "situs": situs_of.get(p), "matched_street": why.split(":", 1)[1], "first_vs_236": p not in grp})
fp = {x["pid"] for x in cand if x["first_vs_236"]}
rep["unlinked"] = dict(sorted(c.items()))
rep["candidate_links"] = len(cand); rep["candidate_links_by_src"] = dict(collections.Counter(x["src"] for x in cand))
rep["candidate_properties"] = len({x["pid"] for x in cand})
rep["first_permit_vs_236"] = len(fp); rep["first_permit_net_of_part7"] = len(fp - p7); rep["first_permit_net_of_part7_and_held"] = len(fp - p7 - held)
with open(f"{OUT}/candidates.jsonl", "w") as f:
    for x in cand: f.write(json.dumps(x) + "\n")
s30 = random.Random(20261201).sample(cand, min(30, len(cand)))
with open(f"{OUT}/sample30.tsv", "w") as f:
    f.write("src\tpermit_number\tprinted_key\tzip\tpid\tsitus\tfirst_vs_236\tdecision\n")
    for x in s30: f.write(f"{x['src']}\t{x['permit_number']}\t{x['key']}\t{x['zip']}\t{x['pid']}\t{x['situs']}\t{x['first_vs_236']}\t\n")
json.dump(rep, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(rep, indent=1))
