"""BxCoMAT corroborated rerun (Oracle ruling + addendum), rule tag situs_bxcomat_unique.
Candidate: the printed number+street+zip maps to exactly one non-blank BxCoMAT PropID. Then, same filters for every source:
 1 retired: PropID must be an active County7 parcel; drop if legal or situs matches MERGE|DELETED|INACTIVE|PER PLAT|SPLIT
   (or the older retired/merged-into markers) or the BCAD situs is empty.
 2 common area: legal has COMMON|GREENBELT|OPEN SPACE|DRAINAGE|HOA|PARK|ROW or any lot number >= 900.
 3 keep (a) exact: BCAD situs number+street == printed (no other active parcel with that situs in the printed zip);
   keep (3b) same street, other number: multi-unit/commercial/institutional parcel, BxCoMAT lists >=2 numbers for the
   PropID on the printed street, and no other active parcel (any zip) has the printed number+street as situs.
 4 everything else dropped: corner (same number, other street), situs_no_number, different.
Also: blind pooled holdout over links made by other means whose printed address differs from the linked situs.
usage: bxcomat_corrob.py <out dir>"""
import collections, csv, glob, importlib.machinery, importlib.util, json, os, random, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True); N = f"{H}/bexar-in/next"; PG = f"{N}/bxcomat/raw/pages"
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm  # noqa: E402
spec = importlib.util.spec_from_loader("bsab", importlib.machinery.SourceFileLoader("bsab", f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build"))
BSA = importlib.util.module_from_spec(spec); spec.loader.exec_module(BSA)

def street(s):
    s = BSA.CITY_RE.sub("", " ".join((s or "").upper().replace(",", " ").split())).strip(" ,")
    return BSA.strip_trailing_unit(BSA.UNIT_RE.sub("", s).strip(" ,"))
def key(s):
    t = addr_norm.norm(street(s)).split()
    return " ".join(t) if len(t) >= 2 and re.fullmatch(r"\d+[A-Z]?", t[0]) else None
def split(k): n, s = k.split(" ", 1); return n, s
rep = collections.OrderedDict()

# ---- BxCoMAT index ----
idx = collections.defaultdict(set); pid_keys = collections.defaultdict(set); rows = 0
for f in glob.glob(f"{PG}/*.json"):
    for x in json.load(open(f))["features"]:
        a = x["attributes"]; rows += 1
        parts = [a.get(k) or "" for k in ("HOUSE_NUMB", "PreDir", "Street_Nam", "Street_Typ", "PostDir")]
        k = key(" ".join(p.strip() for p in parts if p and p.strip()))
        z = (a.get("ZIPCode") or "").strip()[:5]
        pid = (a.get("PropID") or "").strip()
        pid = str(int(float(pid))) if re.fullmatch(r"\d+(\.0+)?", pid) and float(pid) > 0 else ""
        if not k: continue
        if pid: pid_keys[pid].add(k)
        if re.fullmatch(r"\d{5}", z): idx[(k, z)].add(pid)
rep["bxcomat_rows"] = rows

# ---- County ----
cp = pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet",
                   columns=["parcel_identifier", "property_legal_description_text", "property_usage_type", "property_type"]).to_pydict()
legal = {str(p): str(l or "").upper() for p, l in zip(cp["parcel_identifier"], cp["property_legal_description_text"])}
usage = dict(zip(map(str, cp["parcel_identifier"]), cp["property_usage_type"]))
ptype = dict(zip(map(str, cp["parcel_identifier"]), cp["property_type"]))
situs = {}
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    a, z, p, _ = line.rstrip("\n").split("\t"); situs[p] = (a.strip(), z.strip())
RET = re.compile(r"\bMERGE|\bDELETED\b|\bINACTIVE\b|\bPER PLAT\b|\bSPLIT\b|\bRETIRED\b")
def retired_v2(p):
    l = legal.get(p, "")
    if any(m != p for m in re.findall(r"\bINTO\s+(?:PID\s*#?\s*)?(\d{4,})", l)): return "merged_into"
    if re.search(rf"\b{p}\s*\(D\)|\d{{4}}\s*-?\s*DELETED\b", l): return "deleted"
    if RET.search(l) or RET.search(situs.get(p, ("", ""))[0].upper()): return "retired_word"
    if not situs.get(p, ("", ""))[0]: return "situs_empty"
    return None
F1 = os.environ.get("BX_F1", "v4")
def _new_before(t, m): return bool(re.search(r"\bNEW\b[^|]{0,40}$", t[:m.start()]))
PLAT_NEW = re.compile(r"CREATED\s+PER\s+PLAT|\bN/?A\b[^|]{0,30}PER\s+PLAT|REMAIN|CORR|CRCTD|\bLOT\b[^|]{0,40}PER\s+PLAT\s+\d")
def retired_v3(p):
    """Oracle 2026-12-01 filter-1 narrowing: retired only on MERGE / DELETED / INACTIVE / MERGE INTO / SPLIT INTO; PER PLAT and SPLIT
    ignored when NEW precedes them; bare PER PLAT retired only on KILLED wording or text without new-parcel wording (hand reading)."""
    l = legal.get(p, ""); t = l + " | " + situs.get(p, ("", ""))[0].upper()
    if any(m != p for m in re.findall(r"\bINTO\s+(?:PID\s*#?\s*)?(\d{4,})", l)): return "merged_into"
    if re.search(rf"\b{p}\s*\(D\)", l): return "deleted"
    ms = list(re.finditer(r"\bMERGE", t))  # Oracle 2026-12-01: NEW ... MERGE is a new parcel unless MERGE(D) INTO / DELETED / KILLED
    if ms and not (F1 == "v4" and all(_new_before(t, m) for m in ms) and not re.search(r"\bMERGED?\s+INTO\b|\bDELETED\b|\bKILL", t)):
        return "merge"
    if re.search(r"\bDELETED\b", t): return "deleted"
    if re.search(r"\bINACTIVE\b", t): return "inactive"
    if any(not _new_before(t, m) for m in re.finditer(r"\bSPLIT\s+INTO\b", t)): return "split_into"
    if any(not _new_before(t, m) for m in re.finditer(r"\bPER\s+PLAT\b", t)):
        if re.search(r"\bKILL", t): return "per_plat_killed"
        if not PLAT_NEW.search(t): return "per_plat_other"
    if not situs.get(p, ("", ""))[0]: return "situs_empty"
    return None
retired = retired_v3 if F1 in ("v3", "v4") else retired_v2
COMMON = re.compile(r"\bCOMMON\b|\bGREENBELT\b|\bOPEN SPACE\b|\bDRAINAGE\b|\bHOA\b|\bPARK\b|\bROW\b")
def common(p):
    l = legal.get(p, "")
    if COMMON.search(l): return "common_word"
    if any(int(n) >= 900 for n in re.findall(r"\bLOTS?\s+(\d+)", l)): return "lot_ge_900"
    return None
MULTI_USE = {"Commercial", "Church", "Industrial", "Utility", "AutoSalesRepair"}
def multi(p): return ptype.get(p) in ("Building", "MultipleFamily") or usage.get(p) in MULTI_USE
active = {p for p in legal if not retired(p)}
skey = {p: (key(a), z) for p, (a, z) in situs.items()}
by_situs_z = collections.defaultdict(set); by_situs = collections.defaultdict(set)
for p, (k, z) in skey.items():
    if k and p in active: by_situs_z[(k, z)].add(p); by_situs[k].add(p)
DIRS = {"N", "S", "E", "W", "NE", "NW", "SE", "SW"}
def nodir(k): t = k.split(); return " ".join([t[0]] + [x for x in t[1:] if x not in DIRS])
by_nodir = collections.defaultdict(set)  # Oracle v2 ruling 1/2: situs equal once a directional is added/removed or the zip ignored
for p, (k, z) in skey.items():  # every County parcel, not only filter-1 active: "NEW/CREATED PER PLAT" parcels match the
    if k: by_nodir[nodir(k)].add(p)  # retired regex but are the newest owners of an address (418 10TH ST -> 1455189)
DROP_PIDS = {"391011"}  # Oracle v2 ruling 3
rep["county_properties"] = len(legal); rep["active"] = len(active)

def classify(addr, zips):
    """-> (pid or None, class/drop reason, bxcomat pid if any)"""
    k = key(addr); zips = [z[:5] for z in zips if z and re.fullmatch(r"\d{5}", z[:5])]
    if not k or not zips: return None, "no_number_or_zip", None
    s = set().union(*(idx.get((k, z), set()) for z in zips))
    if not s: return None, "no_bxcomat_row", None
    if len(s) > 1 or "" in s: return None, "several_or_blank_propids", None
    p = next(iter(s))
    if p not in legal: return None, "f1:not_county_parcel", p
    if p in DROP_PIDS: return None, "oracle_dropped_pid", p
    r = retired(p)
    if r: return None, f"f1:{r}", p
    c = common(p)
    if c: return None, f"f2:{c}", p
    sk, sz = skey[p]
    if not sk: return None, "d:situs_no_number", p
    n, st = split(k); sn, sst = split(sk)
    if sk == k:
        if any(by_situs_z[(k, z)] - {p} for z in zips + [""]): return None, "a_drop:situs_shared", p  # BCAD situs rows without zip count too
        if by_nodir[nodir(k)] - {p}: return None, "a_drop:dir_or_zip_variant", p
        return p, "a", p
    if sst == st:
        if not multi(p): return None, "3b_drop:not_multi", p
        if len({split(x)[0] for x in pid_keys[p] if split(x)[1] == st}) < 2: return None, "3b_drop:bxcomat_lt2_on_street", p
        if by_situs[k] - {p}: return None, "3b_drop:printed_is_other_situs", p
        if by_nodir[nodir(k)] - {p}: return None, "3b_drop:dir_or_zip_variant", p
        return p, "3b", p
    if sn == n: return None, "d:corner", p
    return None, "d:different", p

# ---- published / staged sets ----
pi = pq.read_table(f"{H}/bexar-data/atlas/pi236/property_improvement.parquet", columns=["permit_number", "request_identifier"])
pub = {str(x).strip() for c in pi.column_names for x in pi.column(c).to_pylist() if x}
grp = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/pi236/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
CS = f"{H}/workspace/.amp/in/orb-backup/cosa-share"
p7 = set(open(f"{CS}/part7_first_permit_props.txt").read().split()); held = set(open(f"{CS}/held_first_permit_props.txt").read().split())
W10 = f"{H}/bexar-data/converted10/_work"
one_edit = [json.loads(l) | {"_src": s} for s in ("sa", "buildsa") for l in open(f"{W10}/links-part7-{s}.jsonl")]
staged = {x["ap_number"] for x in one_edit}

# printed addresses of SA / BuildSA rows (linked + unlinked)
def load_printed(files):
    d = {}
    for f in files:
        for l in open(f):
            r = json.loads(l); k = r.get("key") or r.get("address")
            if k: d[r["permit_number"]] = (k, r.get("zip") or "", r.get("reason"))
    return d
sa_pr = load_printed([f"{H}/bexar-data/converted/_work/sa-permits/links.jsonl", f"{H}/bexar-data/converted/_work/sa-permits/unlinked.jsonl"])
bsa_pr = load_printed([f"{H}/bexar-data/converted3/_work/buildsa-permits/links.jsonl", f"{H}/bexar-data/converted6/_work/buildsa-p5/links.jsonl",
                       f"{H}/bexar-data/converted6/_work/buildsa-p5/unlinked.jsonl"])

# ---- pooled blind holdout: other-means links whose printed address differs from the linked situs ----
ho = []  # (src, rule, addr, zip, true pid)
for x in map(json.loads, open(f"{H}/bexar-data/converted9/_work/links-part6-sa.jsonl")):
    if x["ap_number"] in sa_pr: a, z, _ = sa_pr[x["ap_number"]]; ho.append(("sa-legacy", x["rule"], a, z, x["bcad_prop_id"]))
for x in one_edit:
    ho.append(("sa-legacy" if x["_src"] == "sa" else "buildsa", x["rule"], x["printed_street"], x["printed_zip"], x["bcad_prop_id"]))
for x in map(json.loads, open(f"{H}/bexar-data/converted8/_work/staged-6/links.jsonl")):
    if x["rule"].startswith("unit:buildsa") and x["key"] in bsa_pr:
        a, z, _ = bsa_pr[x["key"]]; ho.append(("buildsa", x["rule"], a, z, x["pid"]))
CITIES = ["liveoak", "alamoheights", "terrellhills", "windcrest", "shavanopark", "olmospark", "hcv", "leonvalley", "cibolo"]
for c in CITIES:
    for x in map(json.loads, open(f"{N}/mgo-{c}/sfx/links.jsonl")):
        if x["rule"] == "situs_suffix_omitted_unique": ho.append((f"mgo-{c}", x["rule"], x["address"], x["zip"], x["bcad_prop_id"]))
hc = collections.defaultdict(collections.Counter); hex_ = collections.defaultdict(list); seen = set()
for src, rule, a, z, t in ho:
    t = str(t); k = key(a)
    if (src, a, z, t) in seen: continue
    seen.add((src, a, z, t))
    if k and skey.get(t) == (k, (z or "")[:5]): continue  # printed == linked situs: not an other-means test item
    p, cls, bp = classify(a, [z])
    lab = cls if p else cls
    if bp is None: hc[("nolink", src)][lab] += 1; continue
    ok = "same" if bp == t else "different"
    for g in (("class", lab), ("class_src", f"{lab}|{src}"), ("class_rule", f"{lab}|{rule}")): hc[g][ok] += 1
    if ok == "different" and lab in ("a", "3b") and len(hex_[lab]) < 25: hex_[lab].append([src, rule, a, z, t, bp, situs.get(t), situs.get(bp)])
def agr(c): n = c["same"] + c["different"]; return {"n": n, "same": c["same"], "different": c["different"], "agreement": round(100 * c["same"] / n, 2) if n else None}
rep["holdout"] = {"items": len(seen),
                  "by_class": {k[1]: agr(v) for k, v in sorted(hc.items()) if k[0] == "class"},
                  "by_class_src": {k[1]: agr(v) for k, v in sorted(hc.items()) if k[0] == "class_src"},
                  "by_class_rule": {k[1]: agr(v) for k, v in sorted(hc.items()) if k[0] == "class_rule"},
                  "not_linked": {k[1]: dict(v) for k, v in sorted(hc.items()) if k[0] == "nolink"}, "different_examples": hex_}

# ---- apply to unlinked rows ----
UNL = ("unmatched", "ambiguous", "ambiguous-normalized", "ambiguous-bare")
recs = []  # (src, permit, addr, zips, reason, issued?)
for n, (a, z, why) in sa_pr.items():
    if why in UNL: recs.append(("sa-legacy", n, a, [z], why))
for n, (a, z, why) in bsa_pr.items():
    if why in UNL: recs.append(("buildsa", n, a, [z], why))
for c in ["liveoak", "alamoheights", "terrellhills", "windcrest", "shavanopark", "olmospark-redo", "hcv", "leonvalley", "cibolo"] + [c for c in os.environ.get("BX_EXTRA_MGO", "").split(",") if c]:
    for r in map(json.loads, open(f"{N}/mgo-{c}/bx/unlinked_unmatched.jsonl")):
        if r["status_class"] == "issued": recs.append((f"mgo-{c}", f"MGO:{c}:{r['permit_number']}", r["address"], [r["zip"]], "unmatched"))
for r in map(json.loads, open(f"{N}/lv2124/bx/unlinked_unmatched.jsonl")):
    recs.append(("lv-report-2021-2024", r["permit_number"], r["address"], [r["zip"]], "unmatched"))
s6 = {json.loads(l)["key"]: json.loads(l)["reason"] for l in open(f"{H}/bexar-data/converted8/_work/staged-6/unlinked.jsonl")}
# Converse inputs can be swapped (2026-12-01 backfill): BX_CONVERSE_CSV (parsed permits) + BX_CONVERSE_UNLINKED (staged-sources unlinked.jsonl)
if os.environ.get("BX_CONVERSE_UNLINKED"):
    s6 = {k: v for k, v in s6.items() if not k.startswith("CONVERSE-SG-")}
    s6 |= {json.loads(l)["key"]: json.loads(l)["reason"] for l in open(os.environ["BX_CONVERSE_UNLINKED"]) if json.loads(l)["source"] == "converse-smartgov"}
CONV = ["78109", "78148", "78239", "78244"]
for r in csv.DictReader(open(os.environ.get("BX_CONVERSE_CSV", f"{N}/converse/x/data/building-permits.csv"))):
    k = f"CONVERSE-SG-{r['permit_number'].strip()}"
    if k in s6: recs.append(("converse-smartgov", k, r["site_address"], re.findall(r"\b(\d{5})\b", r.get("city_line") or "")[:1] or CONV, s6.pop(k)))
for r in csv.DictReader(open(f"{N}/hollywood-park/in/hollywood_park_permits.csv")):
    if r["permit_number"] in s6: recs.append(("hollywood-park-report", r["permit_number"], r["address"], ["78232"], s6.pop(r["permit_number"])))
rep["staged6_unlinked_not_found"] = list(s6)
app = collections.Counter(); cand = []
for src, n, a, zips, why in recs:
    if src in ("sa-legacy", "buildsa") and (n in pub or n in staged): app[f"{src}:published_or_staged"] += 1; continue
    app[f"{src}:in"] += 1
    p, cls, bp = classify(a, zips); app[f"{src}:{cls}"] += 1
    if p: cand.append({"src": src, "permit_number": n, "address": a, "zips": zips, "linker_reason": why, "pid": p, "class": cls,
                       "situs": situs[p], "first_vs_236": p not in grp, "first_net": p not in grp and p not in p7 and p not in held})
rep["apply"] = dict(sorted(app.items()))
def summ(xs):
    f236 = {x["pid"] for x in xs if x["first_vs_236"]}; net = {x["pid"] for x in xs if x["first_net"]}
    return {"links": len(xs), "properties": len({x["pid"] for x in xs}), "first_vs_236": len(f236), "net_first_after_p7_held": len(net)}
rep["candidates"] = {cls: {"all": summ([x for x in cand if x["class"] == cls]),
                           "by_src": {s: summ([x for x in cand if x["class"] == cls and x["src"] == s]) for s in sorted({x["src"] for x in cand if x["class"] == cls})}}
                     for cls in ("a", "3b")}
rep["candidates"]["all"] = summ(cand)
with open(f"{OUT}/candidates.jsonl", "w") as f:
    for x in cand: f.write(json.dumps(x) + "\n")

# ---- hand-check samples: per class 30 (all if fewer), >=15 first-permit, >=5 per source ----
rnd = random.Random(20261201)
for cls in ("a", "3b"):
    xs = [x for x in cand if x["class"] == cls]
    if len(xs) <= 30: pick = xs
    else:
        pick = []
        for s in sorted({x["src"] for x in xs}):
            ys = [x for x in xs if x["src"] == s]; rnd.shuffle(ys); ys.sort(key=lambda x: not x["first_net"]); pick += ys[:5]
        rest = [x for x in xs if x not in pick]; rnd.shuffle(rest)
        need = max(0, 15 - sum(x["first_net"] for x in pick))
        fp = [x for x in rest if x["first_net"]][:need]; pick += fp; rest = [x for x in rest if x not in fp]
        pick += rest[:max(0, 30 - len(pick))]
    with open(f"{OUT}/handcheck-{cls}.jsonl", "w") as f:
        for x in pick:
            p = x["pid"]; st = split(key(x["address"]))[1]
            f.write(json.dumps(x | {"legal": legal[p], "usage": usage.get(p), "type": ptype.get(p),
                                    "bxcomat_on_street": sorted(k for k in pid_keys[p] if split(k)[1] == st)[:12]}) + "\n")
json.dump(rep, open(f"{OUT}/summary.json", "w"), indent=1)
print(json.dumps({k: v for k, v in rep.items() if k not in ("holdout",)}, indent=1))
print(json.dumps({k: rep["holdout"][k] for k in ("items", "by_class", "by_class_src", "not_linked")}, indent=1))
