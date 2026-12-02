#!/usr/bin/env python3
"""Precision check of the new SA link rules on a signal independent of the address.

Signal: the permit's applicant text (Primary Applicant + A/P Name) shares a name with a BCAD owner of the
linked property (person last name, >= 3 letters, or a company name's first significant word), owners taken
from the live County tables (person / company rows of that property: the sale buyers).
Calibration, per basis on the same 300 sampled links: agreement with the linked property (observed) and
with a random property in the same zip (chance). Reference: the existing rules (street+zip, street-unique-no-zip).
Relative precision = (observed - chance) / (reference observed - reference chance).
Also counts links whose export row has a Parcel value, and how often it equals the linked account.
"""
import collections, json, os, random, re, zipfile
import pyarrow.parquet as pq

H = os.path.expanduser("~")
W = f"{H}/bexar-work/new"
C = f"{H}/bexar-in/live/county"
SITUS = f"{H}/bexar-in/permits2/x/bexar-data/converted/_work/sa-permits/situs.tsv"
STOP = {"THE", "INC", "LLC", "LTD", "CO", "CORP", "COMPANY", "OF", "AND", "HOMES", "HOME", "TX", "TEXAS", "LP",
        "SAN", "ANTONIO", "BUILDERS", "CONSTRUCTION", "TRUST", "ESTATE", "BANK", "NATIONAL", "ASSOCIATION", "USE", "DO", "NOT"}
tok = lambda s: {t for t in re.sub(r"[^A-Z ]", " ", str(s or "").upper()).split() if len(t) >= 3 and t not in STOP}

# pid -> property_cid, zip -> pids
pc_of = {}
for l in open(f"{H}/bexar-data/converted/_work/published-seeds.jsonl"):
    d = json.loads(l); pc_of[d["parcel_identifier"]] = d["property_cid"]
zip_pids = collections.defaultdict(list)
for l in open(SITUS):
    k, z, pid, _ = l.rstrip("\n").split("\t")
    if z: zip_pids[z].append(pid)
# property_cid -> owner name tokens
owners = collections.defaultdict(set)
t = pq.read_table(f"{C}/person.parquet", columns=["last_name", "property_cid"])
for n, p in zip(*(t.column(c).to_pylist() for c in ("last_name", "property_cid"))):
    owners[p] |= tok(n)
t = pq.read_table(f"{C}/company.parquet", columns=["name", "property_cid"])
for n, p in zip(*(t.column(c).to_pylist() for c in ("name", "property_cid"))):
    w = [x for x in re.sub(r"[^A-Z ]", " ", str(n or "").upper()).split() if len(x) >= 3 and x not in STOP]
    if w: owners[p].add(w[0])
del t

links = collections.defaultdict(list)
for l in open(f"{W}/links.jsonl"):
    d = json.loads(l); links[d["basis"]].append(d)
random.seed(20261127)
samples = {b: random.sample(L, min(20000, len(L))) for b, L in links.items()}  # candidates; keep 300 with applicant text
need = {d["permit_number"] for L in samples.values() for d in L}
need_pids = {d["pid"] for L in samples.values() for d in L}
app, parcel = {}, {}
for pid in need_pids:
    with zipfile.ZipFile(f"{W}/prepared/{pid}.zip") as z:
        for r in json.loads(z.read("captures/permits.json"))["rows"]:
            n = str(r["A/P #"]).strip()
            if n in need:
                app[n] = tok(r.get("Primary Applicant")) | tok(r.get("A/P Name"))
                if str(r.get("Parcel") or "").strip(): parcel[n] = str(r["Parcel"]).strip()
agree = lambda a, pid: bool(a & owners.get(pc_of.get(pid), set()))
out = {}
for b, L in sorted(samples.items()):
    s = [d for d in L if app.get(d["permit_number"])][:300]
    obs = sum(agree(app[d["permit_number"]], d["pid"]) for d in s)
    ch = 0
    for d in s:
        zp = zip_pids.get(d["zip"]) or [x for xs in zip_pids.values() for x in xs[:1]]
        alt = random.choice([x for x in zp if x != d["pid"]] or zp)
        ch += agree(app[d["permit_number"]], alt)
    pr = [d for d in L if d["permit_number"] in parcel]
    out[b] = {"links": len(links[b]), "sample": len(s), "owner_name_agree": obs, "rate": round(obs / max(len(s), 1), 4),
              "chance_agree": ch, "chance_rate": round(ch / max(len(s), 1), 4),
              "with_parcel_column": len(pr), "parcel_equals_account": sum(parcel[d["permit_number"]].lstrip("0") == d["pid"].lstrip("0") for d in pr),
              "agree_examples": [(d["permit_number"], d["key"], d["zip"], d["pid"]) for d in s if agree(app[d["permit_number"]], d["pid"])][:3]}
ref = [out[b] for b in ("street+zip", "street-unique-no-zip") if b in out]
r_obs = sum(x["owner_name_agree"] for x in ref) / sum(x["sample"] for x in ref)
r_ch = sum(x["chance_agree"] for x in ref) / sum(x["sample"] for x in ref)
for b, x in out.items():
    x["relative_precision_vs_existing_rules"] = round((x["rate"] - x["chance_rate"]) / (r_obs - r_ch), 3) if r_obs > r_ch else None
print(json.dumps({"reference_rate": round(r_obs, 4), "reference_chance": round(r_ch, 4), "by_basis": out}, indent=1))
