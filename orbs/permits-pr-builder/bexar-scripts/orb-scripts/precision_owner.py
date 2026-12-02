#!/usr/bin/env python3
"""Precision per link basis, conditioned on an informative owner-name signal.

For each link: applicant tokens (Primary Applicant + A/P Name) vs BCAD owner names (person last names, company
first word) of every property in the zip (the permit zip, or for no-zip rules the linked property's zip). The
link is "decidable" when the applicant name matches the owners of 1..3 properties in that zip (a rare owner
name). Precision = share of 300 random decidable links per basis whose linked property is one of them.
"""
import collections, json, os, random, re, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
H = os.path.expanduser("~")
W = f"{H}/bexar-work/new"
C = f"{H}/bexar-in/live/county"
SITUS = f"{H}/bexar-in/permits2/x/bexar-data/converted/_work/sa-permits/situs.tsv"
import pyarrow.parquet as pq
STOP = {"THE", "INC", "LLC", "LTD", "CO", "CORP", "COMPANY", "OF", "AND", "HOMES", "HOME", "TX", "TEXAS", "LP",
        "SAN", "ANTONIO", "BUILDERS", "CONSTRUCTION", "TRUST", "ESTATE", "BANK", "NATIONAL", "ASSOCIATION", "USE", "DO", "NOT"}
tok = lambda s: {t for t in re.sub(r"[^A-Z ]", " ", str(s or "").upper()).split() if len(t) >= 3 and t not in STOP}

pc_of = {}
for l in open(f"{H}/bexar-data/converted/_work/published-seeds.jsonl"):
    d = json.loads(l); pc_of[d["property_cid"]] = d["parcel_identifier"]
own = collections.defaultdict(set)  # pid -> tokens
t = pq.read_table(f"{C}/person.parquet", columns=["last_name", "property_cid"])
for n, p in zip(t.column(0).to_pylist(), t.column(1).to_pylist()):
    if p in pc_of: own[pc_of[p]] |= tok(n)
zip_of, inv = {}, collections.defaultdict(lambda: collections.defaultdict(set))  # zip -> token -> pids
for l in open(SITUS):
    k, z, pid, _ = l.rstrip("\n").split("\t")
    if z and pid not in zip_of:
        zip_of[pid] = z
        for x in own.get(pid, ()): inv[z][x].add(pid)
basis_of = {}
for l in open(f"{W}/links.jsonl"):
    d = json.loads(l); basis_of[d["permit_number"]] = (d["basis"], d["pid"], d["zip"])
# applicant frequency over every linked row: homeowners file few permits, contractors many
freq = collections.Counter()
for f in os.listdir(f"{W}/prepared"):
    with zipfile.ZipFile(f"{W}/prepared/{f}") as zf:
        for r in json.loads(zf.read("captures/permits.json"))["rows"]:
            a = " ".join(str(r.get("Primary Applicant") or "").upper().split())
            if a: freq[a] += 1
dec = collections.defaultdict(list); tot = collections.Counter(b for b, _, _ in basis_of.values())
for f in os.listdir(f"{W}/prepared"):
    with zipfile.ZipFile(f"{W}/prepared/{f}") as zf:
        for r in json.loads(zf.read("captures/permits.json"))["rows"]:
            n = str(r["A/P #"]).strip()
            b, pid, z = basis_of[n]
            z = z or zip_of.get(pid)
            if not z: continue
            hits = set()
            a = " ".join(str(r.get("Primary Applicant") or "").upper().split())
            if not a or freq[a] > 3 or re.search(r"\b(INC|LLC|LTD|CO|CORP|COMPANY|SERVICES?|PLUMB\w*|ELEC\w*|ROOF\w*|AIR|A/C|HEATING|POOLS?|CONSTR\w*|BUILD\w*|HOMES|SOLAR|FENCE|SYSTEMS?|LP)\b", a):
                continue
            for x in tok(a):
                s = inv[z].get(x)
                if s and len(s) <= 3: hits |= s
            if 1 <= len(hits) <= 3:
                dec[b].append((n, pid, sorted(hits), r.get("Primary Applicant"), " ".join(str(r.get(k) or "").strip() for k in ("Str#", "PreDir", "Str Name", "Suffix")), z))
random.seed(20261127)
out = {}
for b in sorted(dec):
    s = random.sample(dec[b], min(300, len(dec[b])))
    ok = sum(pid in h for _, pid, h, *_ in s)
    allok = sum(pid in h for _, pid, h, *_ in dec[b])
    out[b] = {"links": tot[b], "decidable": len(dec[b]), "sample": len(s), "agree": ok, "precision": round(ok / len(s), 4),
              "all_decidable_precision": round(allok / len(dec[b]), 4),
              "disagree_examples": [(n, a, k, z, pid, h) for n, pid, h, a, k, z in s if pid not in h][:6]}
print(json.dumps(out, indent=1))
