"""Oracle T-afc2abf4 conditions on the no-zip situs rule (situs_exact_nozip_unique).
 a  parcel situs city = issuing city (SAN ANTONIO for sa-legacy/buildsa, LEON VALLEY for lv2124)
 b  permit zip: parcel representative point (County Parcels layer) inside that 2020 ZCTA  [b_geo]
    fallback measured separately: the CAD (hgo) situs text zip equals the permit zip     [b_text]
 c  raw location / address field names no other street address
 d  holdout: countywide-unique number+street (zip ignored) on rows the main linker links by street+zip
usage: nozip_checks.py <links.jsonl> <raw-dir> <rows.jsonl> <out-dir>"""
import collections, glob, json, os, random, re, sys
import pyarrow.parquet as pq
import shapely.geometry as sg
H = os.path.expanduser("~")
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/vendor/oracle-bexar/common")
import addr_norm, situs_link  # noqa: E402
import importlib.machinery, importlib.util  # noqa: E402
spec = importlib.util.spec_from_loader("bsab", importlib.machinery.SourceFileLoader("bsab", f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build"))
BSA = importlib.util.module_from_spec(spec); spec.loader.exec_module(BSA)
LINKS, RAW, ROWS, OUT = sys.argv[1:5]; os.makedirs(OUT, exist_ok=True)
A = f"{H}/bexar-data/atlas/county6"; PI = f"{H}/bexar-data/atlas/pi214"
CITY = {"sa-legacy": "SAN ANTONIO", "buildsa": "SAN ANTONIO", "lv2124": "LEON VALLEY"}

# parcel geometry + ZCTA polygons
geo = collections.defaultdict(list)
for f in glob.glob(f"{RAW}/parcels_*.geojson"):
    for x in json.load(open(f))["features"]:
        geo[str(int(x["properties"]["PropID"]))].append(sg.shape(x["geometry"]))
zcta = []
for f in glob.glob(f"{RAW}/zcta_*.geojson"):
    for x in json.load(open(f))["features"]:
        zcta.append((x["properties"]["ZCTA5"], sg.shape(x["geometry"])))
def zcta_of(pid):
    gs = geo.get(pid)
    if not gs: return None
    pt = max(gs, key=lambda g: g.area).representative_point()
    hits = {z for z, g in zcta if g.contains(pt)}
    return next(iter(hits)) if len(hits) == 1 else "?"

# CAD (hgo) situs text: '<street> <CITY>, TX <zip>' (postal_code empty on these rows)
ad = pq.read_table(f"{A}/county_address.parquet", columns=["request_identifier", "unnormalized_address", "postal_code", "source_http_request"]).to_pydict()
cad = {}
SITUS_TXT = re.compile(r"^(.*?)\s+(" + "|".join(re.escape(c) for c in BSA.CITIES) + r"),\s*TX\s+(\d{5})")
for r, u, z, s in zip(*ad.values()):
    m = SITUS_TXT.match(u or "")
    if not z and m:  # the situs row of the CAD record: no postal_code column, city + zip only in the text
        cad.setdefault(r, (m[2], m[3]))
legal = dict(zip(*pq.read_table(f"{A}/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text"]).to_pydict().values()))
grp = set(pq.read_table(f"{PI}/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())

def held_sets():
    s = set()
    for f in (f"{H}/bexar-in/next/units/final/first_permit_property_ids.txt", f"{H}/bexar-in/next/lv2124/out/first_permit_property_ids.txt",
              "/tmp/bsb_fp.txt", f"{H}/bexar-in/next/mgo-liveoak/out/first_permit_with_expired.txt"):
        s |= set(open(f).read().split())
    s |= {r["bcad_prop_id"] for r in map(json.loads, open(f"{H}/bexar-in/next/ossf/bexar-candidate-ossf-dated.jsonl"))}
    s |= {str(r["parcel_identifier"]) for n in ("sa_legacy_rename_relinks", "sa_legacy_pip_relinks_classA") for r in map(json.loads, open(f"{H}/bexar-in/next/sa-relink/in/{n}.jsonl"))}
    s |= {r["link"]["prop_id"] for r in map(json.loads, open(f"{H}/bexar-in/next/fm-occ/in/fm_permit_events_linked.jsonl"))}
    s |= {r["bcad_property_id"] for n in ("balcones_heights_permits", "china_grove_aug2026_permits") for r in map(json.loads, open(f"{H}/bexar-in/next/suburbs/in/{n}.jsonl"))}
    return s - grp
held = held_sets()

ADDR_IN_RAW = re.compile(r"(?<![#\w])(\d{2,6})\s+(?:[NSEW]\s+)?([A-Z][A-Z]{2,})")
UNITCTX = re.compile(r"(?:SUITE|STE|UNIT|APT|BLDG|BUILDING|BLD|#|PLAT|LOT|PARCEL|ID|PERMIT|NCB|CB|BLK|BLOCK|PHASE|FLOOR|FL|ROOM|RM|SPACE|SP|NO\.?)\s*[:#]?\s*$")
def raw_other_address(x):
    raw = " ".join(str(x.get("raw") or "").upper().split())
    if x["src"] == "buildsa": raw = ""  # the Accela address field is the address itself
    num = x["key"].split()[0]
    for m in ADDR_IN_RAW.finditer(raw):
        if UNITCTX.search(raw[:m.start()]) or m[1] == num: continue
        if m[2] in ("SAN", "AND", "THRU", "THROUGH", "WEST", "EAST", "NORTH", "SOUTH", "SF", "SQ", "FT", "FEET", "UNITS", "AMP", "TON", "GAL", "GALLON", "LF", "KW", "SQFT", "STORY", "STORIES", "CARS", "ACRES", "AC"): continue
        return m[0]
    return None

L = [json.loads(l) for l in open(LINKS)]
st = collections.Counter(); keep_geo, keep_text = [], []
for x in L:
    p = x["pid"]; st["rows"] += 1
    c = cad.get(p)
    city = c[0] if c else (re.search(r"(SAN ANTONIO|LEON VALLEY|[A-Z]+)$", x["situs"])[0])
    x["situs_city"], x["situs_zip_text"] = city, (c[1] if c else None)
    x["in_parcel_layer"] = p in geo; x["merged_note"] = bool(re.search(r"MERGE[D]? INTO", legal.get(p) or ""))
    if city != CITY[x["src"]]: st["drop:a_city"] += 1; continue
    o = raw_other_address(x)
    if o: st["drop:c_raw_other_address"] += 1; x["raw_other"] = o; continue
    if x["zip"]:
        zg = zcta_of(p)
        okg = zg == x["zip"]; okt = x["situs_zip_text"] == x["zip"]
        st["b_geo:" + ("pass" if okg else "no_parcel_geometry" if zg is None else "zcta_differs")] += 1
        st["b_text:" + ("pass" if okt else "missing" if not x["situs_zip_text"] else "differs")] += 1
    else:
        okg = okt = True; st["b:no_permit_zip(a only)"] += 1
    x["link_rule"] = "situs_exact_nozip_unique"
    if okg: keep_geo.append(x)
    if okt: keep_text.append(x)

def fp(ks): return {x["pid"] for x in ks if x["pid"] not in grp}
res = {"counts": dict(sorted(st.items())), "held_now": len(held)}
for name, ks in (("strict_geo", keep_geo), ("text_zip", keep_text)):
    f = fp(ks)
    res[name] = {"permits": len(ks), "properties": len({x['pid'] for x in ks}), "first_permit_vs_214": len(f), "net_of_held": len(f - held),
                 "merged_note_props": len({x['pid'] for x in ks if x['merged_note'] and x['pid'] in f}),
                 "not_in_parcel_layer_props": len({x['pid'] for x in ks if not x['in_parcel_layer'] and x['pid'] in f})}
    with open(f"{OUT}/kept_{name}.jsonl", "w") as fh:
        for x in ks: fh.write(json.dumps(x) + "\n")
    open(f"{OUT}/first_permit_{name}.txt", "w").write("\n".join(sorted(f - held, key=int)) + "\n")

# d. holdout
idx = situs_link.SitusIndex(f"{A}/situs.tsv", "norm")
cw = collections.defaultdict(set)
for line in open(f"{A}/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t")
    cw[addr_norm.norm(BSA.CITY_RE.sub("", k).strip(" ,"))].add(pid)
h = collections.Counter(); addr = {}; bad = []
for line in open(ROWS):
    r = json.loads(line)
    if r["src"] == "lv2124": continue
    key = r["key"] if r["src"] == "sa-legacy" else BSA.strip_trailing_unit(BSA.UNIT_RE.sub("", r["street"]).strip(" ,"))
    if not r["zip"] or not re.match(r"\d+[A-Z]?\s+\S", key): continue
    cands, basis, why = idx.link(key, r["zip"], True)
    if why is not None or "street+zip" not in basis: continue
    h["main_linked"] += 1
    c = cw.get(addr_norm.norm(key), set())
    if len(c) != 1: h["countywide_not_unique"] += 1; continue
    same = next(iter(c)) == cands[0]
    h["same" if same else "different"] += 1
    addr[(addr_norm.norm(key), r["zip"])] = same
    if not same and len(bad) < 15: bad.append((r["n"], key, r["zip"], cands[0], next(iter(c))))
# d2. independent holdout: permits #214 publishes that the main linker cannot match; does the rule land on #214's parcel?
pc = pq.read_table(f"{PI}/parcel.parquet", columns=["parcel_identifier", "property_cid"]).to_pydict(); c2p = dict(zip(pc["property_cid"], pc["parcel_identifier"]))
t = pq.read_table(f"{PI}/property_improvement.parquet", columns=["permit_number", "property_cid"]).to_pydict()
pubp = collections.defaultdict(set)
for nn, cc in zip(t["permit_number"], t["property_cid"]): pubp[str(nn).strip()].add(c2p.get(cc))
nozip = set()
for line in open(f"{A}/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t")
    if not z: nozip.add(pid)
h2 = collections.Counter(); bad2 = []; a2 = collections.defaultdict(list)
for line in open(ROWS):
    r = json.loads(line)
    if not r["pub"] or r["src"] == "lv2124": continue
    key = r["key"] if r["src"] == "sa-legacy" else BSA.strip_trailing_unit(BSA.UNIT_RE.sub("", r["street"]).strip(" ,"))
    if not re.match(r"\d+[A-Z]?\s+\S", key): continue
    cands, basis, why = idx.link(key, r["zip"], True)
    if why != "unmatched": continue
    c = cw.get(addr_norm.norm(key), set())
    if len(c) != 1 or next(iter(c)) not in nozip: continue
    tgt = next(iter(c)); ok = tgt in pubp.get(r["n"], ())
    h2["same" if ok else "different"] += 1
    a2[(addr_norm.norm(key), tgt)].append(ok)
    if not ok and len(bad2) < 40 and all(b[2] != key for b in bad2): bad2.append((r["src"], r["n"], key, r["zip"], tgt, sorted(x for x in pubp.get(r["n"], ()) if x)))
n2 = h2["same"] + h2["different"]
da = [sum(v) / len(v) >= .5 for v in a2.values()]
res["holdout_published"] = {**h2, "n": n2, "distinct_addresses": len(da), "distinct_agreement": round(sum(da) / len(da), 5) if da else None, "agreement": round(h2["same"] / n2, 5) if n2 else None, "examples_different": bad2}
n = h["same"] + h["different"]; na = len(addr)
res["holdout"] = {**h, "n": n, "agreement": round(h["same"] / n, 5) if n else None,
                  "distinct_addresses": na, "distinct_agreement": round(sum(addr.values()) / na, 5) if na else None, "examples_different": bad}
res["holdout"]["note"] = "tautological: a countywide-unique key can only match its own street+zip link"
json.dump(res, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(res, indent=1))
drops = [x for x in L if x.get("raw_other")]
for x in random.Random(1).sample(drops, min(10, len(drops))): print("c-drop", x["n"], x["key"], "|", x["raw"][:70], "| ->", x["raw_other"])
