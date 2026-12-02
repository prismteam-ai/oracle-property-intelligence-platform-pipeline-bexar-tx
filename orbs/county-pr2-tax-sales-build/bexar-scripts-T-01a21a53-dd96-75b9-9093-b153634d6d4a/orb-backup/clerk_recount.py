"""Recount the Clerk merge (bexar-sources.yaml merge.rule, merge_county.py _deed_key matching) against #190's County
group, read from its merged tables (deed, sales_history_has_deed, parcel), and check the probe accounts for overlap.
usage: clerk_recount.py <#190 tables dir> <clerk props dir> <probe captures dir> <out.json>
"""
import collections, glob, json, os, sys, zipfile
import pyarrow.parquet as pq

T, CP, PROBE, OUT = sys.argv[1:5]
W = os.path.expanduser("~/bexar-data/converted/_work/publish")


def tab(name, cols):
    return pq.ParquetDataset(sorted(glob.glob(f"{T}/{name}/*.parquet"))).read(columns=cols).to_pylist()


def key(d):
    n = str(d.get("instrument_number") or "").strip().lstrip("0")
    vp = (str(d.get("volume") or d.get("book") or "").strip().lstrip("0"), str(d.get("page") or "").strip().lstrip("0"))
    return n, vp


pid = {r["property_cid"]: str(r["parcel_identifier"]) for r in tab("parcel", ["property_cid", "parcel_identifier"])}
by_prop = collections.defaultdict(list)  # property_cid -> base deeds
for r in tab("deed", ["cid", "property_cid", "instrument_number", "volume", "book", "page"]):
    by_prop[r["property_cid"]].append(r)
base_deeds = sum(len(v) for v in by_prop.values())
cid_of = {p: c for c, p in pid.items()}
keep = json.load(open(f"{W}/county/keep.json"))
pub_ids = json.load(open(f"{W}/pub-ids.json"))
kept_published = {"1036105", "1091497", "1251282", "1253767", "1312636", "1383590", "1402041", "1446053", "1446159", "1447660",
                  "1450851", "1460810", "1465534", "292854", "501820", "664118", "664495"}
st = collections.Counter()
kp = collections.Counter()
clerk_ids = set()
for z in glob.glob(f"{CP}/*/*.zip"):
    i = os.path.basename(z)[:-4]
    clerk_ids.add(i)
    pc = cid_of.get(i)
    if not pc:
        st["clerk_property_not_in_group"] += 1
        continue
    with zipfile.ZipFile(z) as f:
        cdeeds = [json.loads(f.read(n)) for n in f.namelist() if n.startswith("data/deed_")]
    base = by_prop.get(pc, [])
    nk, vk = {}, {}
    for d in base:
        n, vp = key(d)
        if n:
            nk.setdefault(n, []).append(d["cid"])
        if all(vp):
            vk.setdefault(vp, []).append(d["cid"])
    removed = set()
    for d in cdeeds:
        n, vp = key(d)
        hit = (nk.get(n) if n else None) or (vk.get(vp) if all(vp) else None)
        if hit:
            removed.update(hit); st["clerk_deeds_matched"] += 1
        else:
            st["clerk_deeds_added_unmatched"] += 1
    st["properties_touched"] += 1
    st["clerk_deeds"] += len(cdeeds)
    st["base_deeds_removed"] += len(removed)
    st["base_deeds_kept_on_touched"] += len(base) - len(removed)
    if i in kept_published:
        kp["properties"] += 1; kp["base_deeds"] += len(base); kp["removed"] += len(removed); kp["clerk_deeds"] += len(cdeeds)
st["base_deeds_total"] = base_deeds
st["base_deeds_on_untouched_properties"] = base_deeds - st["base_deeds_removed"] - st["base_deeds_kept_on_touched"]
st["base_deeds_kept_total"] = base_deeds - st["base_deeds_removed"]
probe = {os.path.basename(z)[:-4] for z in glob.glob(f"{PROBE}/*/*.zip")}
nk_ = json.load(open(f"{W}/county/not-kept.json"))
notkept_ids = {pub_ids[c] for v in nk_.values() for c in v if c in pub_ids}
gap = {l.strip() for l in open(os.path.expanduser("~/bexar-data/bcad/account-list/in-list-not-published.txt")) if l.strip()}
out = {"recount": dict(st), "kept_published_17": dict(kp),
       "probe": {"accounts": len(probe), "in_group": len(probe & set(pid.values())), "in_gap_list": len(probe & gap),
                 "in_not_kept": len(probe & notkept_ids), "with_clerk_output": len(probe & clerk_ids)}}
json.dump(out, open(OUT, "w"), indent=1)
print(json.dumps(out, indent=1))
