import csv, gzip, json, os, re, collections, pyarrow.parquet as pq
H = os.path.expanduser("~"); N = 752257; P4 = f"{H}/bexar-in/part4"
grp = set(pq.read_table(f"{H}/bexar-data/converted4/publish/pi-pr3/tables/parcel/part-00000.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
cur = set(pq.read_table(f"{H}/bexar-in/live/county4/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
SUF = {'DR':'DR','DRIVE':'DR','RD':'RD','ROAD':'RD','ST':'ST','STREET':'ST','AVE':'AVE','AVENUE':'AVE','BLVD':'BLVD','LN':'LN','LANE':'LN','TRL':'TRL','TRAIL':'TRL','CT':'CT','COURT':'CT','CIR':'CIR','CIRCLE':'CIR','PL':'PL','PLACE':'PL','WAY':'WAY','PKWY':'PKWY','HWY':'HWY','LOOP':'LOOP','PASS':'PASS','PATH':'PATH','RUN':'RUN','TER':'TER','XING':'XING','BND':'BND','BEND':'BND','CV':'CV','COVE':'CV','HL':'HL','HILL':'HL','PT':'PT','PARK':'PARK','SQ':'SQ'}
DIR = {'NORTH':'N','SOUTH':'S','EAST':'E','WEST':'W'}
def key(a):
    a = a.upper().replace('.', ' ').replace(',', ' ')
    a = re.sub(r'\s(UNIT|APT|STE|SUITE|LOT|SPACE|SPC|TRLR|BLDG)\b.*$', '', a); a = re.sub(r'#.*$', '', a)
    w = [DIR.get(x, x) for x in a.split()]
    if len(w) > 2 and w[-1] in SUF: w[-1] = SUF[w[-1]]
    return ' '.join(w)
idx = collections.defaultdict(set); nozip = collections.defaultdict(set)
CITY = re.compile(r'\s+(SAN ANTONIO|CONVERSE|SOMERSET|ELMENDORF|ADKINS|VON ORMY|ATASCOSA|HELOTES|LIVE OAK|UNIVERSAL CITY|SCHERTZ|SELMA|CHINA GROVE|ST HEDWIG|SAINT HEDWIG|KIRBY|LEON VALLEY|BOERNE|CASTROVILLE|LYTLE|MACDONA|SAN ANTONIO TX)?(\s+TX)?\s*$')
for l in open(f"{H}/bexar-data/atlas/county4/situs.tsv"):
    s, z, pid, _ = l.rstrip('\n').split('\t')
    if not s[:1].isdigit(): continue
    if z: idx[(key(s), z)].add(pid)
    else: nozip[key(CITY.sub('', s.upper()))].add(pid)
seen = set(); out = {}
def add(name, props):
    props = (props & cur) - grp
    out[name] = dict(first_permit=len(props), new_after_prior=len(props - seen)); seen.update(props)
    return props
# TDHCA
st = collections.Counter(); tp = collections.defaultdict(set); tlinks = []
for r in csv.DictReader(open(f"{P4}/tdhca/x/countywide/tdhca-mh-installations/mh-install-bexar.csv")):
    k = key(re.sub(r'\(.*$', '', r['addr_clean'] or r['SITE_ADDR_LINE1'])); p = idx.get((k, r['site_zip'][:5])) or nozip.get(k, set())
    if len(p) == 1: st['linked'] += 1; pid = next(iter(p)); tp[pid].add(r['HOME_LABEL_NBR']); tlinks.append((r['HOME_LABEL_NBR'], pid))
    else: st['ambiguous' if p else 'nomatch'] += 1
print("tdhca", dict(st), "properties", len(tp))
json.dump(tlinks, open(f"{P4}/tdhca/links.json", "w"))
add("tdhca-mh-installations", set(tp))
x = set(open(f"{P4}/xydemo/x/first-permit-prop-ids.txt").read().split())
for f in ["links-opendata-xy-hidden", "links-opendata-xy-etj", "links-sa-demolition"]:
    add(f[6:], {r["bcad_prop_id"] for r in map(json.loads, gzip.open(f"{P4}/xydemo/x/{f}.jsonl.gz", "rt"))})
tw = collections.Counter(); twp = set()
for r in map(json.loads, open(f"{P4}/twdb/x/twdb-water-wells-links.jsonl")):
    if r["proposed_use"] in ("Injection", "Test Well"): tw["dropped_" + r["proposed_use"]] += 1; continue
    twp.add(r["parcel_identifier"])
print("twdb", dict(tw), "properties", len(twp))
add("twdb-water-wells", twp)
h4 = set()
for f in os.listdir(f"{H}/bexar-in/held-next-4/buildsa-2a-rules"):
    if f.endswith(".jsonl.gz"): h4 |= {r["bcad_prop_id"] for r in map(json.loads, gzip.open(f"{H}/bexar-in/held-next-4/buildsa-2a-rules/{f}", "rt"))}
add("held-next-4 (upper bound; A/P dedupe pending)", h4)
add("olmos-park", set(json.load(open(f"{H}/bexar-in/suburban/olmos-park/first-permit-pids.json"))))
bh = collections.defaultdict(set)
for r in csv.DictReader(open(f"{P4}/bhcg/x/links.csv")): bh[r["city"]].add(r["bcad_prop_id"])
for c in ("balcones-heights", "china-grove"): add(c + " (upper bound)", bh[c])
import glob
uc = set()
for r in csv.DictReader(open(glob.glob(f"{P4}/uc/x/**/links.csv", recursive=True)[0])):
    if r["rule"] == "smartgov-parcel-page-situs-single-bcad": uc.add(r["bcad_prop_id"])
add("universal-city (single-BCAD situs only)", uc)
rp = glob.glob(f"{P4}/row/x/**/links.csv", recursive=True)
prim = [p for p in rp if "variant" not in p][0]; var = [p for p in rp if "variant" in p]
add("sa-row primary", {r["bcad_prop_id"] for r in csv.DictReader(open(prim))})
union_primary = len(seen)
if var: add("sa-row utility variant (NOT approved)", {r["bcad_prop_id"] for r in csv.DictReader(open(var[0]))})
print("UNION primary only", union_primary, "short", 7523 - union_primary)
for k, v in out.items(): print(f"{k:48s} {v['first_permit']:6d} {v['new_after_prior']:6d}")
print("UNION", len(seen), f"+{len(seen)/N*100:.2f} pts", "gate 7523", "PASS" if len(seen) >= 7523 else f"short {7523-len(seen)}")
print("xy-demo file union check", len((x & cur) - grp), "of", len(x))
