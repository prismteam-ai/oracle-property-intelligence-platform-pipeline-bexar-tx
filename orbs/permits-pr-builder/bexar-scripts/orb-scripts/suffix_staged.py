"""Per-source proof of situs_suffix_omitted_unique for staged sources linked by lib/linker.py (Converse SmartGov,
Hollywood Park): rows the linker leaves unmatched without the rule and links with it. Holdout = such rows whose number
#214 already publishes from that source, compared with #214's parcel. Out ~/bexar-in/next/t4/staged/<source>.jsonl + summary.
usage: suffix_staged.py <staged-sources-6.json>"""
import collections, csv, json, os, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); T = f"{H}/code/oracle-bexar-convert/bexar-convert/tracks"
sys.path.insert(0, f"{T}/staged-sources/lib"); sys.path.insert(0, f"{T}/sa-permits/lib")
import linker, suffix_omitted  # noqa
cfg = json.load(open(sys.argv[1])); OUT = f"{H}/bexar-in/next/t4/staged"; os.makedirs(OUT, exist_ok=True)
lk = linker.Linker(f"{H}/bexar-data/atlas/county7/situs.tsv")
PI = f"{H}/bexar-data/atlas/pi214"
t = pq.read_table(f"{PI}/property_improvement.parquet", columns=["permit_number", "property_cid", "source_http_request"]).to_pydict()
par = pq.read_table(f"{PI}/parcel.parquet", columns=["property_cid", "parcel_identifier"]).to_pydict()
c2p = dict(zip(par["property_cid"], map(str, par["parcel_identifier"]))); grp = set(c2p.values())
pub_conv = collections.defaultdict(set)
for n, pc, s in zip(*t.values()):
    if n and s and "ci-converse-tx.smartgov" in s: pub_conv[str(n)].add(c2p.get(pc))

def rows(name):
    c = cfg[name]
    if name == "converse-smartgov":
        for r in csv.DictReader(open(c["permits"], encoding="utf-8-sig")):
            if str(r.get("keep", "")).lower() in ("1", "true", "yes"):
                yield r["permit_number"].strip(), r["site_address"], re.findall(r"\b(\d{5})\b", r.get("city_line") or "")[:1] or ["78109", "78148", "78239", "78244"], pub_conv
    else:
        for r in csv.DictReader(open(c["permits"])):
            yield r["permit_number"], r["address"], ["78232"], {}

res = {}
for name in ("converse-smartgov", "hollywood-park"):
    st = collections.Counter(); links = []
    for n, addr, zips, pub in rows(name):
        p0, b0 = lk.link(addr, zips)
        p1, b1 = lk.link(addr, zips, suffix_rule=True)
        if b1 != suffix_omitted.RULE: continue
        assert p0 is None
        if n in pub: st["holdout_" + ("same" if p1 in pub[n] else "different")] += 1; continue
        st["added"] += 1; links.append({"source": name, "n": n, "address": addr, "zips": zips, "pid": p1, "first_permit": p1 not in grp})
    with open(f"{OUT}/{name}.jsonl", "w") as f:
        for x in links: f.write(json.dumps(x) + "\n")
    res[name] = {**st, "properties": len({x["pid"] for x in links}), "first_permit": len({x["pid"] for x in links if x["first_permit"]})}
json.dump(res, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(res, indent=1))
