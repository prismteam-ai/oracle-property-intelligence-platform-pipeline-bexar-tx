"""Oracle lever #5: place SA legacy permits with Census TIGER historical address ranges (2000, 2008-2010).

A permit is placed when its (street, ZIP) names a TIGER edge side whose range holds its house number with the
same parity; the number is interpolated along the edge, offset OFFSET_M to that side, and the point must fall in
exactly one parcel polygon of the County group (#197 geometry). All vintages that place it must agree.
usage: tiger_place.py <out-dir> [offset_m]
"""
import csv, gzip, json, math, os, random, re, sys, collections
import numpy as np, pyarrow.parquet as pq, shapefile, shapely
from shapely import STRtree

H = os.path.expanduser("~"); OUT = sys.argv[1]; OFFSET_M = float(sys.argv[2]) if len(sys.argv) > 2 else 15.0
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
from addr_norm import bare  # noqa: E402
os.makedirs(OUT, exist_ok=True)
X = f"{H}/bexar-data/tiger/x"; LAT0, LON0 = 29.45, -98.5; KX = 111320 * math.cos(math.radians(LAT0)); KY = 110574


def proj(lon, lat):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)


HWY = [(r"\bFARM[ -]TO[ -]MARKET( ROAD| RD)?\b|\bF ?M( ROAD| RD)?\b", "FM"),
       (r"\bINTERSTATE( HIGHWAY| HWY)?\b|\bI ?H\b|\bI(?= ?-? ?\d)", "IH"),
       (r"\b(STATE )?LOOP\b|\bLP\b", "LOOP"),
       (r"\bU ?S( HIGHWAY| HWY)?\b(?= ?\d)|\bUNITED STATES HIGHWAY\b", "US HWY"),
       (r"\bSTATE (HIGHWAY|HWY)\b|\bS ?H\b(?= ?\d)|\bTX\b(?= ?-? ?\d)", "SH")]


def street_key(s):
    """Upper case, highways canonicalized, USPS-normalized with the suffix dropped (the #188 bare key)."""
    s = s.upper().replace("-", " ")
    for p, r in HWY:
        s = re.sub(p, r, s)
    return bare("1 " + re.sub(r"\s+", " ", s).strip())[2:]


def num(v):
    v = str(v or "").strip()
    return int(v) if v.isdigit() else None


# --- parcels ---------------------------------------------------------------------------------------
g = pq.read_table(f"{H}/bexar-data/atlas/county197geo/geometry.parquet", columns=["request_identifier", "polygon"])
pids, polys = [], []
for pid, pj in zip(g.column(0).to_pylist(), g.column(1).to_pylist()):
    if not pj:
        continue
    ring = json.loads(pj)
    if ring and isinstance(ring[0], list):
        ring = ring[0]
    if len(ring) < 3:
        continue
    p = shapely.Polygon([proj(q["longitude"], q["latitude"]) for q in ring])
    if not p.is_valid:
        p = p.buffer(0)
    pids.append(pid); polys.append(p)
pids = np.array(pids); tree = STRtree(polys)
print("parcels", len(pids), flush=True)


def parcel_at(x, y):
    hit = tree.query(shapely.Point(x, y), predicate="within")
    return pids[hit[0]] if len(hit) == 1 else None


# --- TIGER segments: key (street, zip) -> [(vintage, coords, side, from, to)] -------------------------
SEG = collections.defaultdict(list)


def add(vint, names, coords, side, f, t, z):
    if f is None or t is None or not z or len(coords) < 2:
        return
    for n in names:
        if n:
            SEG[(n, z)].append((vint, coords, side, f, t))


for y in (2010, 2009, 2008):
    e = shapefile.Reader(f"{X}/tl_{y}_48029_edges/tl_{y}_48029_edges")
    geo = {}
    for sr in e.iterShapeRecords(fields=["TLID", "MTFCC"]):
        if sr.record["MTFCC"].startswith("S"):
            geo[sr.record["TLID"]] = [proj(*pt) for pt in sr.shape.points]
    names = collections.defaultdict(set)
    for r in shapefile.Reader(f"{X}/tl_{y}_48029_featnames/tl_{y}_48029_featnames").iterRecords(fields=["TLID", "FULLNAME"]):
        if r["TLID"] in geo and r["FULLNAME"]:
            names[r["TLID"]].add(street_key(r["FULLNAME"]))
    for r in shapefile.Reader(f"{X}/tl_{y}_48029_addr/tl_{y}_48029_addr").iterRecords(fields=["TLID", "FROMHN", "TOHN", "SIDE", "ZIP"]):
        if r["TLID"] in geo:
            add(y, names[r["TLID"]], geo[r["TLID"]], r["SIDE"], num(r["FROMHN"]), num(r["TOHN"]), r["ZIP"])
    print("tiger", y, len(SEG), flush=True)

# TIGER 2000 (fixed-width RT1/RT2/RT4/RT5/RT6)
R = f"{X}/tgr48029/TGR48029"
fx = lambda l, a, b: l[a - 1:b].strip()  # noqa: E731
co = lambda s: int(s) / 1e6  # noqa: E731
rt1 = {}
for l in open(R + ".RT1", encoding="latin-1"):
    if fx(l, 56, 58).startswith("A"):
        rt1[fx(l, 6, 15)] = l
shp = collections.defaultdict(list)
for l in open(R + ".RT2", encoding="latin-1"):
    t = fx(l, 6, 15)
    if t in rt1:
        rq = int(fx(l, 16, 18))
        for i in range(10):
            a = 19 + i * 19; lo, la = fx(l, a, a + 9), fx(l, a + 10, a + 18)
            if lo and int(lo) != 0:
                shp[t].append((rq, i, co(lo), co(la)))
fn = {}
for l in open(R + ".RT5", encoding="latin-1"):
    fn[fx(l, 11, 18)] = " ".join(x for x in (fx(l, 19, 20), fx(l, 21, 50), fx(l, 51, 54), fx(l, 55, 56)) if x)
alt = collections.defaultdict(set)
for l in open(R + ".RT4", encoding="latin-1"):
    for i in range(5):
        f = fx(l, 19 + 8 * i, 26 + 8 * i)
        if f and f in fn:
            alt[fx(l, 6, 15)].add(street_key(fn[f]))
n2000 = 0
for t, l in rt1.items():
    pts = [(co(fx(l, 191, 200)), co(fx(l, 201, 209)))] + [(lo, la) for _, _, lo, la in sorted(shp[t])] + [(co(fx(l, 210, 219)), co(fx(l, 220, 228)))]
    coords = [proj(*p) for p in pts]
    nm = {street_key(" ".join(x for x in (fx(l, 18, 19), fx(l, 20, 49), fx(l, 50, 53), fx(l, 54, 55)) if x))} | alt[t]
    add(2000, nm, coords, "L", num(fx(l, 59, 69)), num(fx(l, 70, 80)), fx(l, 107, 111))
    add(2000, nm, coords, "R", num(fx(l, 81, 91)), num(fx(l, 92, 102)), fx(l, 112, 116)); n2000 += 1
rt1_by = rt1
for l in open(R + ".RT6", encoding="latin-1"):
    t = fx(l, 6, 15)
    if t in rt1_by:
        b = rt1_by[t]
        pts = [(co(fx(b, 191, 200)), co(fx(b, 201, 209)))] + [(lo, la) for _, _, lo, la in sorted(shp[t])] + [(co(fx(b, 210, 219)), co(fx(b, 220, 228)))]
        nm = {street_key(" ".join(x for x in (fx(b, 18, 19), fx(b, 20, 49), fx(b, 50, 53), fx(b, 54, 55)) if x))} | alt[t]
        coords = [proj(*p) for p in pts]
        add(2000, nm, coords, "L", num(fx(l, 19, 29)), num(fx(l, 30, 40)), fx(l, 67, 71))
        add(2000, nm, coords, "R", num(fx(l, 41, 51)), num(fx(l, 52, 62)), fx(l, 72, 76))
print("tiger 2000 edges", n2000, "keys", len(SEG), flush=True)


def interp(coords, side, f, t, n):
    frac = 0.5 if f == t else (n - f) / (t - f)
    d = np.hypot(*np.diff(np.array(coords), axis=0).T); L = d.sum()
    if L == 0:
        return None
    s = frac * L; i = 0
    while i < len(d) - 1 and s > d[i]:
        s -= d[i]; i += 1
    (x0, y0), (x1, y1) = coords[i], coords[i + 1]
    k = s / d[i] if d[i] else 0
    x, y = x0 + k * (x1 - x0), y0 + k * (y1 - y0)
    ux, uy = (x1 - x0) / (d[i] or 1), (y1 - y0) / (d[i] or 1)
    nx, ny = (-uy, ux) if side == "L" else (uy, -ux)
    return x + nx * OFFSET_M, y + ny * OFFSET_M


def place(street, zipc, n):
    """-> (pid, detail) or (None, reason)."""
    if n is None or not zipc or not street:
        return None, "no_number_or_zip"
    cands = [s for s in SEG.get((street, zipc), ()) if min(s[3], s[4]) <= n <= max(s[3], s[4]) and s[3] % 2 == s[4] % 2 == n % 2]
    if not cands:
        return None, "no_tiger_range" if (street, zipc) in SEG else "no_tiger_street"
    got = collections.defaultdict(set)
    for v, coords, side, f, t in cands:
        p = interp(coords, side, f, t, n)
        got[v].add(parcel_at(*p) if p else None)
    res = set().union(*got.values())
    if None in res:
        res.discard(None)
        if not res:
            return None, "not_in_one_parcel"
        return None, "vintage_or_segment_disagree"
    if len(res) != 1:
        return None, "vintage_or_segment_disagree"
    return res.pop(), "+".join(str(v) for v in sorted(got))


# --- BCAD situs streets (cause classification) ----------------------------------------------------------
sz = collections.defaultdict(list); scty = set()
for l in open(f"{H}/bexar-data/atlas/county5/situs.tsv"):
    k, z = l.split("\t")[:2]; tk = k.split(" ", 1)
    if len(tk) == 2 and tk[0].isdigit():
        st = street_key(tk[1]); sz[(st, z)].append(int(tk[0])); scty.add(st)


def cause(st, z, n):
    if not z: return "no_zip"
    if n is None: return "no_number"
    if st not in scty: return "street_missing_countywide"
    if (st, z) not in sz: return "street_missing_in_zip"
    v = sz[(st, z)]
    return "number_out_of_range" if not (min(v) <= n <= max(v)) else "number_in_range_not_in_situs"


# --- holdout: 10% of the #188 SA links (seed 188) ---------------------------------------------------------
rng = random.Random(188); hc = collections.Counter(); hs = collections.Counter()
for l in open(f"{H}/bexar-data/converted/_work/sa-permits/links.jsonl"):
    if rng.random() >= 0.10:
        continue
    r = json.loads(l); tk = r["key"].split(" ", 1)
    if len(tk) < 2: continue
    pid, why = place(street_key(tk[1]), r["zip"], num(tk[0]))
    hc["n"] += 1
    if pid is None: hc[why] += 1
    else:
        ok = pid == r["pid"]; hc["same" if ok else "different"] += 1
        hs[(why, ok)] += 1
pr = hc["same"] / max(1, hc["same"] + hc["different"])
print("holdout", dict(hc), f"precision {pr:.4f}", {f"{k[0]}|{k[1]}": v for k, v in hs.items()}, flush=True)

# --- the unmatched SA legacy rows ---------------------------------------------------------------------------------
grp = set(pq.read_table(f"{H}/bexar-data/atlas/pi202/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
cty = set(pq.read_table(f"{H}/bexar-data/atlas/county5/county_parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
tok = {x.strip() for x in open(f"{H}/bexar-data/tiger/in/sa-legacy-token-matched-ap.txt") if x.strip()}
st = collections.Counter(); links = []; bycause = collections.Counter(); bycause_p = collections.Counter()
with open(f"{OUT}/links.jsonl", "w") as o:
    for r in map(json.loads, gzip.open(f"{H}/bexar-data/tiger/in/sa-legacy-unmatched.jsonl.gz", "rt")):
        if r["token_matched"] or r["ap_number"] in tok:
            st["excluded_token_matched"] += 1; continue
        s = street_key(" ".join(x for x in (r["predir"], r["street_name"], r["suffix"], r["postdir"]) if x))
        n = num(r["house_number"]); c = cause(s, r["zip"], n); bycause[c] += 1
        pid, why = place(s, r["zip"], n)
        if pid is None:
            st[why] += 1; continue
        if pid not in cty:
            st["no_county_record"] += 1; continue
        st["placed"] += 1; bycause_p[c] += 1
        rec = {"ap_number": r["ap_number"], "bcad_prop_id": pid, "rule": "sa-legacy-tiger-range", "vintages": why,
               "cause": c, "address": r["street_key_raw"], "zip": r["zip"], "issue_date": r["issue_date"],
               "first_permit": pid not in grp}
        links.append(rec); o.write(json.dumps(rec) + "\n")
props = {x["bcad_prop_id"] for x in links}; fp = {x["bcad_prop_id"] for x in links if x["first_permit"]}
nb = [x for x in links if x["cause"] in ("street_missing_countywide", "street_missing_in_zip")]
summary = {"offset_m": OFFSET_M, "holdout": dict(hc), "holdout_precision": round(pr, 5), "rows": dict(st),
           "causes_all": dict(bycause), "placed_by_cause": dict(bycause_p),
           "placed": len(links), "properties": len(props), "first_permit_properties": len(fp),
           "street_not_in_bcad": {"permits": len(nb), "properties": len({x["bcad_prop_id"] for x in nb}),
                                  "first_permit": len({x["bcad_prop_id"] for x in nb if x["first_permit"]})}}
json.dump(summary, open(f"{OUT}/summary.json", "w"), indent=1)
print(json.dumps(summary))
