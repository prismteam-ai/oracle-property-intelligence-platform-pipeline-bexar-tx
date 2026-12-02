#!/usr/bin/env python3
"""Dedupe the full San Antonio Legacy export capture (run after full_capture.py).

Inputs: <root>/state.json + the XLSX exports of every `done` window (split parents are
ignored: their rows are re-captured by the child day windows), the published permits
(`pi_property_improvement.parquet` from the read-only Atlas copy) and the Accela COSA exports
under <root>/accela/*.csv (Accela record number = <accela seq>-<Hansen A/P #>).
Rules, as in pilot 2:
  1. within the capture: one row per A/P # (first window wins).
  2. published TX/bexar/property_improvement: a legacy row whose A/P # equals a published
     permit_number or request_identifier is dropped (exact number only; an address+date
     check needs the published address join and is left to query-db-loading-matching).
  3. Accela converted subset: the Legacy row is the master; every Accela record whose suffix
     equals a Legacy A/P # is listed in accela_copies_to_drop.json (Accela is not ingested).
Outputs in <root>/dedupe/: report.json, kept_ap_numbers.txt, dropped.jsonl,
accela_copies_to_drop.json.
usage: python3 -I sa_dedupe.py --root <root> --published <pi_property_improvement.parquet>
"""
import argparse, csv, glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xlsx_rows import rows as xlsx_rows
import pyarrow.parquet as pq


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--root", required=True); ap.add_argument("--published", required=True)
    a = ap.parse_args(); root = os.path.expanduser(a.root); out = os.path.join(root, "dedupe"); os.makedirs(out, exist_ok=True)
    state = json.load(open(os.path.join(root, "state.json")))["windows"]
    t = pq.read_table(a.published, columns=["permit_number", "request_identifier", "permit_issue_date", "property_cid"]).to_pylist()
    pub = {str(r["permit_number"]).strip() for r in t} | {str(r["request_identifier"]).strip() for r in t}
    seen, dup_within, dropped, kept = set(), 0, [], []
    issued_after = 0
    for k, w in sorted(state.items()):
        if w.get("status") != "done": continue
        it = list(xlsx_rows(os.path.join(root, w["file"]))); h = it[0]
        for v in it[1:]:
            r = {x: (v[j] if j < len(v) and v[j] is not None else "") for j, x in enumerate(h)}
            n = str(r["A/P #"]).strip()
            if n in seen: dup_within += 1; continue
            seen.add(n)
            m, d, y = r["Iss. Date"].split("/")
            if (int(y), int(m), int(d)) >= (2020, 11, 30): issued_after += 1
            if n in pub: dropped.append({"ap": n, "reason": "in_published_permits", "window": k}); continue
            kept.append(n)
    acc_drop, acc_rows = [], 0
    legacy = set(kept) | {d["ap"] for d in dropped}
    for f in sorted(glob.glob(os.path.join(root, "accela", "*.csv"))):
        for r in csv.DictReader(open(f, encoding="utf-8", errors="replace")):
            acc_rows += 1; rn = r.get("Record Number", "")
            if "-" in rn and rn.split("-", 1)[1].strip() in legacy:
                acc_drop.append({"accela_record": rn, "legacy_ap": rn.split("-", 1)[1].strip(), "type": r.get("Record Type"), "file": os.path.basename(f)})
    open(os.path.join(out, "kept_ap_numbers.txt"), "w").write("\n".join(kept) + "\n")
    with open(os.path.join(out, "dropped.jsonl"), "w") as f:
        for d in dropped: f.write(json.dumps(d) + "\n")
    json.dump(acc_drop, open(os.path.join(out, "accela_copies_to_drop.json"), "w"), indent=0)
    rep = {"rows_unique": len(seen), "duplicate_rows_within_capture": dup_within, "dropped_in_published": len(dropped),
           "kept": len(kept), "issued_on_or_after_2020_11_30": issued_after, "accela_rows_compared": acc_rows,
           "accela_copies_of_legacy_to_drop": len(acc_drop),
           "accela_coverage_note": "Accela exports available: 1980-2004, 2010, 2015, 2019, 2020-01..11-29 (stage 1); other years not compared"}
    json.dump(rep, open(os.path.join(out, "report.json"), "w"), indent=1); print(json.dumps(rep))


if __name__ == "__main__":
    main()
