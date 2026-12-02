"""Part 7 per-source table from the final build's link files: permits, properties, first-permit (not in #236), new (not
counted by an earlier row; rows ordered by new). Also checks the new-property total against the finalized group.
usage: p7_source_table.py"""
import collections, json, os, zipfile
import pyarrow.parquet as pq
H = os.path.expanduser("~"); W10 = f"{H}/bexar-data/converted10/_work"; O = f"{H}/bexar-data/converted11"
grp = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/pi236/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
bxc = {}
for x in map(json.loads, open(f"{H}/bexar-in/next/bxcomat/corrob-v4/candidates.jsonl")):
    c = "exact" if x["class"] == "a" else "same_street_multiunit"
    bxc[(x["pid"], x["permit_number"].removeprefix("CONVERSE-SG-"))] = c; bxc.setdefault((x["pid"], x["src"]), set()).add(c)
RULE = {"sa-legacy-legal-ncb-blk-lot": "legal NCB/block/lot = BCAD legal, street check", "situs_street_one_edit_unique": "situs_street_one_edit_unique",
        "cosa_agol_point_in_parcel_classA": "COSA AGOL point in one parcel + address (class A)", "mgo-address-unique": "unique exact address",
        "situs_suffix_omitted_unique": "situs_suffix_omitted_unique", "cg-parcel+street": "parcel # + street agree",
        "move:sa-legacy:bare-dir-fix:situs-exact": "#236 record moved to its exact situs parcel"}
CITY = {"MGO-LV": "MGO Connect, Leon Valley", "MGO-OP": "MGO Connect, Olmos Park (redo window)", "MGO-CIB": "MGO Connect, Cibolo",
        "MGO-LO": "MGO Connect, Live Oak", "MGO-AH": "MGO Connect, Alamo Heights", "MGO-WC": "MGO Connect, Windcrest"}
MSRC = {"MGO Connect, Leon Valley": "mgo-leonvalley", "MGO Connect, Live Oak": "mgo-liveoak", "MGO Connect, Windcrest": "mgo-windcrest",
        "MGO Connect, Alamo Heights": "mgo-alamoheights", "MGO Connect, Olmos Park (redo window)": "mgo-olmospark-redo"}
rows = collections.defaultdict(lambda: [0, set()])
def add(src, rule, pid, n):
    if rule == "situs_bxcomat_unique":
        c = bxc.get((pid, n)) or "/".join(sorted(bxc.get((pid, MSRC.get(src, "")), {"?"})))
        rule = f"situs_bxcomat_unique ({c})"
    else: rule = RULE.get(rule, rule)
    r = rows[(src, rule)]; r[0] += 1; r[1].add(pid)
for f, src in ((f"{W10}/bx7/links-part7-sa-all.jsonl", "SA legacy"), (f"{W10}/bx7/links-part7-buildsa-all.jsonl", "BuildSA")):
    for x in map(json.loads, open(f)): add(src, x["rule"], x["bcad_prop_id"], x["ap_number"])
for x in map(json.loads, open(f"{O}/_work/staged-7/links.jsonl")):
    k = x["key"]; p = x["pid"]
    if x["source"] == "mgo-connect":
        pre = "-".join(k.split("-")[:2]); add(CITY[pre], x["rule"], p, k[len(pre) + 1:])
    elif x["source"] == "converse-smartgov": add("Converse SmartGov", x["rule"], p, k.removeprefix("CONVERSE-SG-"))
    elif x["source"] == "leon-valley-report": add("Leon Valley reports 2021–2024", x["rule"], p, k)
    elif x["source"] == "lytle-civicgov": add("Lytle CivicGov", x["rule"], p, k)
    elif x["source"] == "published-copy": add("#236 SA legacy records (W SUMMIT fix)", x["rule"], p, k)
    else: raise SystemExit(x)
seen, out = set(), []
order = sorted(rows.items(), key=lambda kv: -len(kv[1][1] - grp))
while order:
    i = max(range(len(order)), key=lambda j: len(order[j][1][1] - grp - seen)); k, (n, ps) = order.pop(i)
    fp = ps - grp; new = fp - seen; seen |= fp
    out.append((k[0], k[1], n, len(ps), len(fp), len(new)))
for r in out: print(" | ".join(map(str, r)))
tot = sum(r[2] for r in out); print("total permits", tot, "properties", len(set().union(*(v[1] for v in rows.values()))), "new", len(seen))
json.dump(out, open(f"{O}/source_table.json", "w"))
