"""Stage 2: unit-addressed links (Wake #227/#229) and street-suffix spelling variants for Bexar.
usage: unit_measure.py <rows.jsonl> <out-dir> [variants.tsv]
  rows.jsonl   unit_rows.py output
  variants.tsv permit-token<TAB>BCAD-suffix pairs accepted as the same suffix (pass 2); without it only
               the pair table is written.
Unit rule: the permit's street (unit removed) + its unit equal exactly one County property's situs street
+ situs unit (or, for a condo/townhome legal description, its legal UNIT), in the permit's zip or with no
situs zip. Gains are first-permit properties against the #202+#214 group (pi214 tables).
"""
import collections, json, os, random, re, sys
import pyarrow.parquet as pq

H = os.path.expanduser("~")
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm, situs_link  # noqa: E402
import importlib.machinery, importlib.util  # noqa: E402
spec = importlib.util.spec_from_loader("bsab", importlib.machinery.SourceFileLoader("bsab", f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build"))
BSA = importlib.util.module_from_spec(spec); sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/vendor/oracle-bexar/common"); spec.loader.exec_module(BSA)

A = f"{H}/bexar-data/atlas/county6"; PI = f"{H}/bexar-data/atlas/pi214"
ROWS, OUT = sys.argv[1], sys.argv[2]; VAR = sys.argv[3] if len(sys.argv) > 3 else None
os.makedirs(OUT, exist_ok=True)
UNIT_RE = re.compile(r"\s+(?:APT|UNIT|STE|SUITE|#)\s*#?\s*([A-Z0-9][A-Z0-9-]*)(?:\s.*)?$|\s*#\s*([A-Z0-9][A-Z0-9-]*)(?:\s.*)?$")
BLDG_RE = re.compile(r"\s+BLDG\s*#?\s*\S+")
CONDO = re.compile(r"CONDO|TOWNHOME|TOWN HOME|TOWNHOUSE")
UNIT_LOC = re.compile(r"(?:^|[\s,(])(?:UNIT|APT|APARTMENT|STE|SUITE|#)\s*#?\s*([A-Z]?\d+[A-Z]?(?:-[A-Z0-9]+)?|[A-Z](?:-?\d+)?)\b")
BLDG_LOC = re.compile(r"\b(?:BLDG|BLD|BU[A-Z]{0,3}ING)\s*#?\s*[A-Z0-9-]+")  # a building number is not a unit (review: BUILDING #5 -> UNIT 5)
LEGAL_UNIT = re.compile(r"\bUNIT\s+#?\s*([A-Z]?\d+[A-Z]?(?:-[A-Z0-9]+)?)\b")


def nunit(u):
    u = re.sub(r"[^A-Z0-9]", "", (u or "").upper())
    return re.sub(r"^0+(?=[0-9A-Z])", "", u) or None


def split_unit(a):
    """'1109 S FLORES ST 103' / '414 CLAY ST UNIT 201' / '8360 ECKHERT RD #C-3' -> (street, unit or None)."""
    a = " ".join(a.upper().replace(",", " ").split())
    m = UNIT_RE.search(a)
    if m:
        return BLDG_RE.sub("", a[:m.start()]).strip(), nunit(m[1] or m[2])
    a = BLDG_RE.sub("", a).strip()
    s = BSA.strip_trailing_unit(a)
    if s != a:
        return s, nunit("".join(a[len(s):].split()))
    return a, None


# ---- County: situs street + unit, legal UNIT for condos ----
legal = dict(zip(*pq.read_table(f"{A}/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text"]).to_pydict().values()))
unit_idx, legal_idx = collections.defaultdict(set), collections.defaultdict(set)
suf_idx = collections.defaultdict(lambda: collections.defaultdict(set))
situs_of = {}
for line in open(f"{A}/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t")
    situs_of[pid] = (k, z)
    street, u = split_unit(BSA.CITY_RE.sub("", k).strip(" ,"))
    nb = addr_norm.norm(street)
    if u:
        unit_idx[(nb, u)].add((pid, z))
    lg = (legal.get(pid) or "").upper()
    if CONDO.search(lg):
        for m in LEGAL_UNIT.finditer(lg):
            legal_idx[(nb, nunit(m[1]))].add((pid, z))
    t = nb.split()
    i = len(t) - 1 - (t[-1] in addr_norm.DIR_ABBR if t else 0)
    if z and i >= 2 and t[i] in set(addr_norm.SUFFIXES.values()):
        suf_idx[(tuple(t[:i]), tuple(t[i + 1:]), z)][t[i]].add(pid)
idx = situs_link.SitusIndex(f"{A}/situs.tsv", "norm")
cty = set(legal)
pc = pq.read_table(f"{PI}/parcel.parquet", columns=["parcel_identifier", "property_cid"]).to_pydict()
grp = set(pc["parcel_identifier"])
variants = {}
if VAR:
    for line in open(VAR):
        if line.strip() and not line.startswith("#"):
            p, b = line.split()[:2]; variants[p] = b


def ucands(table, nb, u, z):
    return {p for p, pz in table.get((nb, u), ()) if not z or not pz or pz == z}


st = collections.Counter(); pairs = collections.Counter(); pair_ex = collections.defaultdict(list)
gain = collections.defaultdict(set); samples = collections.defaultdict(list); links = []
for line in open(ROWS):
    r = json.loads(line)
    src = r["src"]
    if src == "sa-legacy":
        m = UNIT_LOC.search(BLDG_LOC.sub(" ", r["raw"]))
        street, u = r["key"], nunit(m[1]) if m else None
        if not u:
            street, u = split_unit(street)
    else:
        street, u = split_unit(r["street"])
    z = r["zip"]
    has_num = bool(re.match(r"\d+[A-Z]?\s+\S", street))
    cands, basis, why = idx.link(street, z, has_num)
    base = cands[0] if why is None else None
    nb = addr_norm.norm(street)
    st[(src, "rows")] += 1
    # ---- unit rule ----
    if u and has_num:
        st[(src, "unit_rows")] += 1
        cs, cl = ucands(unit_idx, nb, u, z), ucands(legal_idx, nb, u, z)
        c = cs | cl
        if len(c) == 1 and not cl and {nunit(m[1]) for m in LEGAL_UNIT.finditer((legal.get(next(iter(c))) or "").upper())} - {u}:
            st[(src, "unit_situs_legal_conflict")] += 1  # review: situs 7627 CULEBRA RD 118, legal UNIT 113
        elif len(c) == 1:
            U = next(iter(c))
            rule = "situs-unit" if cs and cl else "situs-unit" if cs else "legal-unit"
            if cs and cl:
                rule = "situs+legal-unit"
            cat = ("same-as-street-link" if base == U else "on-complex-property" if base else
                   "street-ambiguous" if why and why.startswith("ambiguous") else "street-unmatched")
            st[(src, f"unit_linked:{rule}:{cat}")] += 1
            if base != U and U in cty:
                fp = U not in grp
                links.append({"src": src, "n": r["n"], "pub": r["pub"], "pid": U, "rule": rule, "cat": cat, "first_permit": fp})
                if fp:
                    gain[(src, rule)].add(U); gain[("all", "unit")].add(U); gain[("all", f"unit:{cat}")].add(U)
                    samples[rule].append({"src": src, "n": r["n"], "raw": r["raw"], "street": street, "unit": u, "zip": z, "pid": U,
                                          "situs": situs_of[U][0], "legal": (legal.get(U) or "")[:140], "cat": cat})
        elif len(c) > 1:
            st[(src, "unit_ambiguous")] += 1
        else:
            st[(src, "unit_no_match")] += 1
    # ---- suffix spelling (only rows the current linker leaves unmatched; published rows are linked already) ----
    if why == "unmatched" and z and has_num and not r["pub"]:
        t = nb.split()
        i = len(t) - 1 - (t[-1] in addr_norm.DIR_ABBR if t else 0)
        if i >= 2:
            hit = suf_idx.get((tuple(t[:i]), tuple(t[i + 1:]), z))
            if hit and len(hit) == 1:
                (bs, pids), = hit.items()
                if t[i] != bs and len(pids) == 1:
                    pairs[(t[i], bs)] += 1
                    if len(pair_ex[(t[i], bs)]) < 3:
                        pair_ex[(t[i], bs)].append(f"{r['n']}: {street} {z} -> {situs_of[next(iter(pids))][0]}")
                    if variants.get(t[i]) == bs:
                        P = next(iter(pids))
                        st[(src, "suffix_linked")] += 1
                        if P in cty:
                            fp = P not in grp
                            links.append({"src": src, "n": r["n"], "pub": r["pub"], "pid": P, "rule": "suffix-variant", "cat": f"{t[i]}={bs}", "first_permit": fp})
                            if fp:
                                gain[(src, "suffix-variant")].add(P); gain[("all", "suffix")].add(P)
                                samples["suffix-variant"].append({"src": src, "n": r["n"], "raw": r["raw"], "street": street, "zip": z, "pid": P,
                                                                  "situs": situs_of[P][0], "pair": f"{t[i]}={bs}"})
allg = gain[("all", "unit")] | gain[("all", "suffix")]
summary = {"counts": {f"{a}|{b}": v for (a, b), v in sorted(st.items())},
           "first_permit_gain": {f"{a}|{b}": len(v) for (a, b), v in sorted(gain.items())},
           "first_permit_gain_total_dedup": len(allg)}
json.dump(summary, open(f"{OUT}/summary.json", "w"), indent=1)
with open(f"{OUT}/suffix-pairs.tsv", "w") as f:
    for (p, b), n in pairs.most_common():
        f.write(f"{p}\t{b}\t{n}\t{' | '.join(pair_ex[(p, b)])}\n")
with open(f"{OUT}/links.jsonl", "w") as f:
    for x in links:
        f.write(json.dumps(x) + "\n")
open(f"{OUT}/first_permit_property_ids.txt", "w").write("\n".join(sorted(allg, key=int)) + "\n")
with open(f"{OUT}/review.jsonl", "w") as f:
    for rule, xs in samples.items():
        for x in random.Random(227).sample(xs, min(20, len(xs))):
            f.write(json.dumps({"rule": rule, **x}) + "\n")
print(json.dumps(summary, indent=1))
