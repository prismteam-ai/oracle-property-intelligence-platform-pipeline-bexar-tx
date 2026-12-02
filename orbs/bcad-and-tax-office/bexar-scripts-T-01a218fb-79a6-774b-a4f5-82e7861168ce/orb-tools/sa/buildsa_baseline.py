"""Proxy for BuildSA's own rules 1+2 links (the precision baseline): open-data permits (building-permits CSVs)
that are NOT in BuildSA 2a's unlinked file, linked by the #188 address rules (link188: street+zip, unique
without zip, normalized, bare) on the CSV ADDRESS against the same situs. One row per permit (first CSV row).
Class from PERMIT TYPE: COMMER if it names Comm/Commercial, RESID if Residential/Res/Re-Roof/home trades, else TRADE.
Writes <work>/base_links.jsonl {ap, pid, basis, rc, bare, applicant}; prints counts.
Usage: buildsa_baseline.py <work> <situs.tsv> <csv> ..."""
import collections, csv, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import Situs, bare_key, link188, raw_key  # noqa: E402

w, situs, csvs = sys.argv[1], sys.argv[2], sys.argv[3:]
unl = {json.loads(l)['A/P #'] for l in open(f"{w}/rows_full.jsonl")}
S = Situs(situs)
RES = re.compile(r"\b(Residential|Res|Re-Roof|Home|Manufactured|Swimming Pool|Carport|Foundation Repair|Solar)\b")
COM = re.compile(r"\b(Comm|Commercial|Annual Maintenance)\b")
ADDR = re.compile(r"^\s*([^,]*?)\s*(?:BEXAR COUNTY)?\s*,.*?(\d{5})?\s*$")
c, seen = collections.Counter(), set()
with open(f"{w}/base_links.jsonl", "w") as fh:
    for f in csvs:
        for r in csv.DictReader(open(f, newline='', encoding='utf-8-sig', errors='replace')):
            ap = r['PERMIT #'].strip()
            if ap in unl or ap in seen:
                continue
            seen.add(ap)
            m = ADDR.match(r['ADDRESS'] or '')
            if not m or not m.group(1):
                c['no_address'] += 1; continue
            k = re.sub(r'\s+BEXAR COUNTY$', '', m.group(1).upper())
            t = k.split(' ', 1)
            num, name = (t[0], t[1] if len(t) > 1 else '') if t[0][:1].isdigit() else ('', k)
            row = {'Str#': num, 'PreDir': '', 'Str Name': name, 'Suffix': '', 'PostDir': '', 'Zip': m.group(2) or ''}
            basis, _, cands = link188(row, S)
            if not basis:
                c['not_linked'] += 1; continue
            pt = r['PERMIT TYPE'] or ''
            rc = 'COMMER' if COM.search(pt) else 'RESID' if RES.search(pt) else 'TRADE'
            c[f'linked:{rc}'] += 1
            fh.write(json.dumps({"ap": ap, "pid": cands[0], "basis": basis, "rc": rc, "bare": bare_key(raw_key(row)),
                                 "applicant": (r['PRIMARY CONTACT'] or '').strip()}) + "\n")
c['permits_not_in_unlinked'] = len(seen)
print(json.dumps(dict(sorted(c.items())), indent=1))
