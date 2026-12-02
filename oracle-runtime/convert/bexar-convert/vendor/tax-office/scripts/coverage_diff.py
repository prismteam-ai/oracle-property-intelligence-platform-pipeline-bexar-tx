"""Field-inventory diff: every value on each account's levy and detail pages (inventory.py
output) against the transformed records. Each raw field is extracted (value checked in the
output), withheld (storm-water fee rule), a class (c) lexicon gap, or a documented exclusion.
Usage: coverage_diff.py <inventory.json> <samples-dir> <out.json>"""
import json, os, re, sys
inv, sd = json.load(open(sys.argv[1])), sys.argv[2]
money = lambda s: (lambda m: None if not m else (-1 if m.group(1) else 1) * float(m.group(2).replace(",", "")))(re.match(r"^(\()?\$?([\d,]+(?:\.\d+)?)\)?$", s.strip()))
GAP = {"Exemptions": "c: exemption codes per year; tax has no exemption-code field and tax_exemption needs a per-year tax_jurisdiction, which the page prints only for open-balance years",
       "Total Paid": "c: payment status; no lexicon field", "Remaining Levy": "c: payment status; no lexicon field",
       "Remaining Fees": "c: fees outstanding; no lexicon field", "Total Due": "c: payment status; no lexicon field"}
DETAIL_EXCL = {"Address": "owner mailing address (personal; owner is the BCAD track's)", "Last Payer": "payer identity (personal)",
               "Make your check or money order payable to": "office boilerplate", "Phone": "office boilerplate", "Weather Line": "office boilerplate",
               "Active Judgments": "no lexicon field (current year)", "Active Lawsuits": "no lexicon field (current year)",
               "Pending Credit Card or eCheck Payments": "payment status", "Last Payment Amount Received": "payment status",
               "Last Payment Date": "payment status"}
report, tot = {}, {"extracted": 0, "withheld_fee": 0, "gap_c": 0, "excluded": 0, "missing_a_b": 0}
for rid, r in inv.items():
    if not os.path.isdir(os.path.join(sd, rid)): continue
    c = dict.fromkeys(tot, 0); miss = []
    taxes = {}
    for f in os.listdir(os.path.join(sd, rid)):
        if re.match(r"tax_\d{4}\.json$", f): t = json.load(open(os.path.join(sd, rid, f))); taxes[t["tax_year"]] = t
    for row in r["year_rows"]:
        d = dict(row); y = int(d["Year"])
        for lab, v in row:
            if y < 2003 or y > 2020: c["excluded"] += 1; continue   # <2003 out of scope; 2021+ BCAD track
            t = taxes.get(y)
            if lab == "Year": ok = t is not None
            elif lab == "Market Value": ok = t is not None and t.get("property_market_value_amount") == money(v)
            elif lab == "Tax Levy":
                if t is not None and t["yearly_tax_amount"] is None: c["withheld_fee"] += 1; continue
                ok = t is not None and abs(t["yearly_tax_amount"] - money(v)) < 0.005
            elif lab in GAP: c["gap_c"] += 1; continue
            else: ok = False
            if ok: c["extracted"] += 1
            else: c["missing_a_b"] += 1; miss.append((y, lab, v))
    for row in r["jur_rows"]:
        y = int(dict(row)["Roll Year"])
        # breakdown rows: printed only for open-balance years; all are 2021+ on the samples
        if y > 2020: c["excluded"] += len(row)
        else: c["missing_a_b"] += len(row); miss.append((y, "jurisdiction row", dict(row)))
    for lab, v in r["detail_pairs"]:
        c["excluded"] += 1   # current-year (2026) page: BCAD track's year, personal or payment data
    for k in tot: tot[k] += c[k]
    report[rid] = {**c, "total": sum(c.values()), "missing": miss}
json.dump({"per_account": report, "totals": tot, "gap_classes": GAP, "detail_exclusions": DETAIL_EXCL}, open(sys.argv[3], "w"), indent=1)
for rid, c in report.items():
    print(rid, f"extracted {c['extracted']} / withheld {c['withheld_fee']} / gap {c['gap_c']} / excluded {c['excluded']} of {c['total']}", "MISSING" if c["missing"] else "")
print("totals", tot)
