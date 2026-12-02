"""Cross-check only (writes no records): Tax Office year-row levy 2021-2026 against the BCAD
track's yearly_tax_amount on the same accounts, and fee/city evidence per account.
Usage: bcad_crosscheck.py <inventory.json> <bcad-samples-dir> <out.json>"""
import json, os, re, sys
inv, bd = json.load(open(sys.argv[1])), sys.argv[2]
money = lambda s: float(s.replace("$", "").replace(",", "").replace("(", "-").replace(")", ""))
rows, summ = [], {"pairs": 0, "exact": 0, "within_0_02": 0}
for rid, r in sorted(inv.items()):
    jur = {}
    for j in r["jur_rows"]:
        d = dict(j); jur.setdefault(int(d["Roll Year"]), []).append((d["Jurisdiction Name"], money(d["Tax Levy"])))
    for row in r["year_rows"]:
        d = dict(row); y = int(d["Year"])
        if y < 2021: continue
        f = os.path.join(bd, rid, f"tax_{y}.json")
        if not os.path.exists(f): continue
        b = json.load(open(f))["yearly_tax_amount"]; a = money(d["Tax Levy"])
        fee = sum(v for n, v in jur.get(y, []) if "STMWTR" in n)
        diff = None if b is None else round(a - b, 2)
        rows.append({"prop_id": rid, "year": y, "act_levy": a, "bcad_yearly": b, "diff": diff, "act_fee_line": fee or None,
                     "diff_minus_fee": None if diff is None else round(diff - fee, 2)})
        if b is not None:
            summ["pairs"] += 1; summ["exact"] += diff == 0; summ["within_0_02"] += abs(diff) <= 0.02
json.dump({"summary": summ, "rows": rows}, open(sys.argv[3], "w"), indent=1)
print(summ)
for x in rows:
    if x["diff"] not in (0, None) : print(x)
