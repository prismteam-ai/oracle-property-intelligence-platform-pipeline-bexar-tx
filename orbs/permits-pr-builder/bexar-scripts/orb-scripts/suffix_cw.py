"""Countywide rule situs_suffix_omitted_unique (Oracle ruling T-afc2abf4, 2026-11-30), on SA legacy + BuildSA rows.
A permit street key equals a BCAD situs key minus its final suffix token (same zip, exactly one property), with:
 a. skip when the base street (pre-dir + name + post-dir, suffix removed) has more than one suffix among ALL situs in the zip;
 b. the permit names no suffix of its own: skip when its last name token, read as a suffix, gives a base street that BCAD
    has in the zip (permit could be that street), or when that token is an abbreviation-only suffix (RD, DR, ST ...);
 c. directionals, ordinals, numbers and any other token must match exactly (token equality; directional words -> Pub 28
    abbreviations on both sides); the main linker keys on the street key only (units are stripped), so no unit part exists;
 d. same zip, exactly one property.
Holdout on published permits (#202/#214), sample of 30 (>=15 first-permit), first-permit recount net of every held set.
usage: suffix_cw.py <part6-parcel-table-dir>   out ~/bexar-in/next/t4/cw/"""
import collections, csv, glob, gzip, json, os, random, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); L = f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib"
sys.path.insert(0, L); import addr_norm, situs_link  # noqa
import importlib.machinery, importlib.util
spec = importlib.util.spec_from_loader("bsab", importlib.machinery.SourceFileLoader("bsab", f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build"))
BSA = importlib.util.module_from_spec(spec); spec.loader.exec_module(BSA)
OUT = f"{H}/bexar-in/next/t4/cw"; os.makedirs(OUT, exist_ok=True)
SITUS = f"{H}/bexar-data/atlas/county7/situs.tsv"
import suffix_omitted  # noqa
SO = suffix_omitted.SuffixOmittedIndex(SITUS)
situs_txt = {}
for line in open(SITUS):
    k, z, pid, _ = line.rstrip("\n").split("\t")
    if z: situs_txt.setdefault(pid, []).append(f"{k} {z}")
idx = situs_link.SitusIndex(SITUS, "norm+bare")

pc = pq.read_table(f"{H}/bexar-data/atlas/pi214/parcel.parquet", columns=["property_cid", "parcel_identifier"]).to_pydict()
c2p = dict(zip(pc["property_cid"], map(str, pc["parcel_identifier"])))
t = pq.read_table(f"{H}/bexar-data/atlas/pi214/property_improvement.parquet", columns=["permit_number", "property_cid"]).to_pydict()
pubp = collections.defaultdict(set)
for n, c in zip(t["permit_number"], t["property_cid"]):
    pubp[str(n).strip()].add(c2p.get(c))
pub_props = set(c2p.values())
p6 = set()
for f in glob.glob(f"{sys.argv[1]}/**/*.parquet", recursive=True):
    p6 |= set(map(str, pq.read_table(f, columns=["parcel_identifier"]).column(0).to_pylist()))
p6 -= pub_props
held = set()
for f in glob.glob(f"{H}/bexar-in/next/**/first_permit*.txt", recursive=True) + [f"{H}/bexar-in/next/fm-occ/accepted_strict9.txt"]:
    held |= {x.strip() for x in open(f) if x.strip()}
for f in [f"{H}/bexar-in/next/sa-relink/classB/classB_reroute_candidates.jsonl", f"{H}/bexar-in/next/cosa-bsb/bexar-candidate-cosa-bsb-orders.jsonl",
          f"{H}/bexar-in/next/ossf/bexar-candidate-ossf-dated.jsonl", f"{H}/bexar-in/next/fm-occ/in/fm_permit_events_linked.jsonl"]:
    for line in open(f):
        r = json.loads(line)
        for k in ("bcad_prop_id", "parcel_identifier", "prop_id"):
            if r.get(k):
                held.add(str(r[k]))
held -= pub_props
# permit numbers part 6 already links another way (class A, rename, unit rules): leave them to that link
taken = set()
for f in glob.glob(f"{H}/bexar-data/converted7/_work/links-part6-*.jsonl"):
    taken |= {json.loads(x)["ap_number"] for x in open(f) if '"suffix-omitted' not in x}


check = SO.link


ho = collections.Counter(); ho_all = collections.Counter(); ho_a = collections.Counter(); bad = []; addr = collections.defaultdict(list)
st = collections.Counter(); links = []
for line in open(f"{H}/bexar-in/next/units/rows.jsonl"):
    r = json.loads(line)
    if r["src"] == "lv2124":
        continue
    key = r["key"] if r["src"] == "sa-legacy" else BSA.strip_trailing_unit(BSA.UNIT_RE.sub("", r["street"]).strip(" ,"))
    key = " ".join(key.upper().split()); z = r["zip"]
    if not z:
        continue
    pid, why = check(key, z)
    if why == "no-rule-match" or why == "no-number":
        continue
    main_why = idx.link(key, z, True)[2]
    if r["pub"]:
        pubs = pubp.get(str(r["n"]), set())
        if main_why is None:
            if pid: ho_all["same" if pid in pubs else "different"] += 1
            continue
        if pid:
            ok = pid in pubs; ho["same" if ok else "different"] += 1; addr[(key, z)].append(ok)
            if not ok and len(bad) < 30: bad.append([r["src"], r["n"], key, z, pid, sorted(x for x in pubs if x)])
        elif why.startswith("a:"):
            c = SO.keys[(tuple(addr_norm._tokens(key)), z)]
            if len(c) == 1: ho_a["same" if next(iter(c)) in pubs else "different"] += 1
            else: ho_a["several-properties"] += 1
        else:
            st["holdout_excluded:" + why] += 1
        continue
    if main_why is None:
        st["unpub:main-linker-links"] += 1; continue
    if why:
        st["unpub:" + why] += 1; continue
    if str(r["n"]) in taken:
        st["unpub:already-linked-in-part6"] += 1; continue
    st[f"unpub:{r['src']}:linked"] += 1
    links.append({"src": r["src"], "n": str(r["n"]), "key": key, "zip": z, "pid": pid, "raw": r.get("raw") or r.get("street") or "",
                  "main_reason": main_why, "first_permit": pid not in pub_props})
fp = {x["pid"] for x in links if x["first_permit"]}
n = ho["same"] + ho["different"]; na = ho_a["same"] + ho_a["different"]; nall = ho_all["same"] + ho_all["different"]
da = [sum(v) / len(v) >= .5 for v in addr.values()]
res = {"holdout_main_unlinked_a_to_c": {**ho, "n": n, "agreement": round(ho["same"] / n, 5),
                                         "distinct_addresses": len(da), "distinct_agreement": round(sum(da) / len(da), 5)},
       "holdout_rows_a_excludes": {**ho_a, "n": na, "agreement": round(ho_a["same"] / na, 5) if na else None},
       "holdout_main_linked_rows_reference": {**ho_all, "n": nall, "agreement": round(ho_all["same"] / nall, 5) if nall else None},
       "examples_different": bad[:10], "counts": dict(sorted(st.items())),
       "links": len(links), "properties": len({x["pid"] for x in links}),
       "first_permit_vs_published": len(fp), "first_permit_also_in_part6": len(fp & p6), "first_permit_also_held": len(fp & held - p6),
       "first_permit_net": len(fp - p6 - held), "part6_new_props_seen": len(p6), "held_props_seen": len(held)}
with open(f"{OUT}/links.jsonl", "w") as f:
    for x in links: f.write(json.dumps(x) + "\n")
open(f"{OUT}/first_permit_net.txt", "w").write("".join(p + "\n" for p in sorted(fp - p6 - held)))
rng = random.Random(20261130)
fpl = sorted({x["pid"] for x in links if x["first_permit"]}); rng.shuffle(fpl)
pick = []
for p in fpl[:15]:
    pick.append(rng.choice([x for x in links if x["pid"] == p]))
rest = [x for x in links if x not in pick]; rng.shuffle(rest); pick += rest[:15]
with open(f"{OUT}/sample30.jsonl", "w") as f:
    for x in pick: f.write(json.dumps({**x, "situs": situs_txt.get(x["pid"])}) + "\n")
json.dump(res, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(res, indent=1))
