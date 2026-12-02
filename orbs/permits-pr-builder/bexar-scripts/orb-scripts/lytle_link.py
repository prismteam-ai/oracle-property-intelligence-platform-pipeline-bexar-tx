"""Lytle CivicGov 4.0 building permits -> BCAD links (part 7). usage: lytle_link.py <data-dir> <out-dir>
Rules: 'cg-parcel+street': Parcel # is a County property id and the Location's street (number when printed) agrees with that
parcel's situs (number+street exact, or street core equal and the printed number, if any, equal); otherwise
'cg-address-unique': a numbered Location matches exactly one County situs in zip 78052 or among the Lytle-polygon parcels.
Issued = Permit # printed and status Approved/Closed (no issue date is printed); Expired held aside; others dropped."""
import collections, csv, json, os, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~")
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm  # noqa: E402
D, OUT = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True)
A = f"{H}/bexar-data/atlas/county6"; PI = f"{H}/bexar-data/atlas/pi236"
ns = lambda s: addr_norm.norm(" ".join(s.upper().replace(",", " ").split()))
def core(s):
    t = [x for x in ns(s).split() if x not in addr_norm.DIR_ABBR]
    if t and t[-1] in set(addr_norm.SUFFIXES.values()): t = t[:-1]
    return t
situs, by_ns = {}, collections.defaultdict(set)
for line in open(f"{A}/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t"); situs[pid] = (k, z); by_ns[ns(k)].add((pid, z))
lytle = {str(int(f["attributes"]["PropID"])) for f in json.load(open(f"{D}/bexar_parcels_in_lytle.json"))["features"]}
grp = set(map(str, pq.read_table(f"{PI}/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
pi = pq.read_table(f"{PI}/property_improvement.parquet", columns=["permit_number", "request_identifier"])
pub = {str(x).strip() for c in ("permit_number", "request_identifier") for x in pi.column(c).to_pylist() if x}
st = collections.Counter(); links = []
for r in csv.DictReader(open(f"{D}/permits_building.csv")):
    st["rows"] += 1
    loc = " ".join(r["Location"].split()); pn = r["Parcel #"].strip(); s = r["Status"].strip(); n = r["Permit #"].strip()
    if "TEST" in (loc + " " + pn).upper(): st["drop:test"] += 1; continue
    if n and s in ("Approved", "Closed"): cls = "issued"
    elif n and s == "Expired": cls = "expired"
    else: st[f"drop:not_issued:{s}{'' if n else ' (no permit #)'}"] += 1; continue
    pid = rule = None
    if pn.isdigit() and pn in situs:
        sk = situs[pn][0]; num = re.match(r"(\d+)\s", loc)
        same = ns(loc) == ns(sk) or (core(loc)[1 if num else 0:] == core(sk)[1:] and (not num or num.group(1) == sk.split()[0]))
        if same: pid, rule = pn, "cg-parcel+street"
        else: st["unlinked:parcel_street_disagree"] += 1; continue
    elif re.match(r"\d+\s+\S", loc):
        c = {p for p, z in by_ns.get(ns(loc), ()) if z == "78052" or p in lytle}
        if len(c) == 1: pid, rule = next(iter(c)), "cg-address-unique"
        else: st["unlinked:" + ("ambiguous" if c else "unmatched")] += 1; continue
    else: st["unlinked:no_bexar_parcel_no_number"] += 1; continue
    if r["source_record_id"] in pub: st["published"] += 1; continue
    st[f"linked:{rule}:{cls}"] += 1
    links.append({"source_record_id": r["source_record_id"], "permit_number": n, "bcad_prop_id": pid, "rule": rule, "status": s,
                  "status_class": cls, "permit_type": r["Permit Type"], "location": loc, "parcel_number": pn, "situs": situs[pid][0],
                  "file_date": r["File Date"], "source_url": r["source_url"], "fetched_at": r["fetched_at"], "sha256": r["sha256"],
                  "raw_file": r["raw_file"], "first_permit": pid not in grp})
iss = [x for x in links if x["status_class"] == "issued"]
sm = {"counts": dict(sorted(st.items())), "permits_issued": len(iss), "properties_issued": len({x["bcad_prop_id"] for x in iss}),
      "first_permit_issued": sorted({x["bcad_prop_id"] for x in iss if x["first_permit"]}),
      "permit_numbers_also_in_236": sorted({x["permit_number"] for x in iss if x["permit_number"] in pub})}
json.dump(sm, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(sm, indent=1))
with open(f"{OUT}/links.jsonl", "w") as f:
    for x in links: f.write(json.dumps(x) + "\n")
for x in links: print(x["source_record_id"], x["permit_number"], x["status"], x["permit_type"], "|", x["location"], "| parcel", x["parcel_number"], "->", x["bcad_prop_id"], x["situs"], "| first" if x["first_permit"] else "")
