"""Read the SA legacy capture exactly as the #188 build does (done windows, receipt sha256 checked,
first window wins per A/P #, Iss. Date <= 2020-11-29) and write one compact JSON line per in-scope row.
Usage: extract_rows.py <capture-root> <vendor-scripts-dir> <out.jsonl>"""
import datetime, hashlib, json, os, sys

root, vend, out = sys.argv[1:4]
sys.path.insert(0, vend)
from xlsx_rows import rows as xlsx_rows  # noqa: E402

KEEP = ("A/P #", "A/P Name", "A/P Type", "Str#", "PreDir", "Str Name", "Suffix", "PostDir", "City/State", "Zip", "Loc",
        "Iss. Date", "Res/Com", "Primary Applicant", "Parcel", "Proc. Date", "Fin. Date", "COO Iss. Date", "New/Existg")
state = json.load(open(os.path.join(root, "state.json")))["windows"]
seen, n, oos = set(), 0, 0
with open(out, "w") as fh:
    for k, w in sorted(state.items()):
        if w.get("status") != "done":
            continue
        f = os.path.join(root, w["file"])
        rec = json.load(open(f + ".receipt.json"))
        if rec.get("sha256") != hashlib.sha256(open(f, "rb").read()).hexdigest():
            sys.exit(f"receipt mismatch {f}")
        it = list(xlsx_rows(f))
        hdr = it[0]
        for i, vals in enumerate(it[1:], start=2):
            r = {h: (vals[j] if j < len(vals) and vals[j] is not None else '') for j, h in enumerate(hdr)}
            ap = str(r["A/P #"]).strip()
            if ap in seen:
                continue
            seen.add(ap)
            try:
                m, d, y = r["Iss. Date"].split("/"); dt = datetime.date(int(y), int(m), int(d))
            except (ValueError, AttributeError):
                oos += 1; continue
            if dt > datetime.date(2020, 11, 29):
                oos += 1; continue
            o = {k2: r.get(k2, "") for k2 in KEEP}
            o["_file"], o["_row"] = rec["file"], i
            fh.write(json.dumps(o) + "\n"); n += 1
print(json.dumps({"rows_in_scope": n, "out_of_scope": oos, "unique": len(seen)}))
