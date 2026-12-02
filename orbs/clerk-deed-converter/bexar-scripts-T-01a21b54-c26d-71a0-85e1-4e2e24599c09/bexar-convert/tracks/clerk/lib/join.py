#!/usr/bin/env python3
"""Join every captured Clerk DEED row to the BCAD deed-history index (the pilot README link rule).

A Clerk row links to BCAD property P only when P's BCAD deed history lists it:
  1. instrument: a BCAD deed_num (not "0"/empty) equals the Clerk docNumber, or
  2. volume/page: BCAD deed_book_id/deed_book_page equal the Clerk OPR volume/page (leading
     zeros and padding ignored), only when the Clerk row has a volume/page.
Basis per (row, property) is "instrument" when any of P's rows matches by number, else
"volume-page" (handler.js linkEvidence returns the first match; this records the stronger one).
Address/legal are never used.

Instrument matches count only for an 11-digit Clerk docNumber (YYYY + 7, the 2000s instrument
series) that is on exactly one Clerk row. Shorter numbers (early-2000 OPR doc numbers, 1-6
digits) collide with BCAD deed_num values from other numbering series: on the full capture, 754
of 1,076 such matches had BCAD/Clerk dates more than a year apart (e.g. Clerk 268 recorded
2000-01-03 vs a BCAD deed 268 dated 2014), against 4,001 of 1,436,807 for 11-digit numbers.
Those rows link by volume/page only.

Not linked on purpose (unlinked ledger reason):
  non-unique-pre-2000-doc-number  a BCAD deed_num equals a short or duplicated Clerk docNumber,
                                  and no volume/page match confirms it.
Everything else unlinked is classified later by report.py.

Usage: join.py <clerk_dir> <bcad-deed-index.jsonl> <out_dir> [workers]
Writes <out_dir>/rows.jsonl.gz (one compact line per Clerk row: id fields + links) and join-stats.json.
"""
import collections
import glob
import gzip
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor


def t0(s):
    s = str(s if s is not None else "").strip()
    return s.lstrip("0") or ("0" if s else "")


def page_rows(rec_path):
    rec = json.load(open(rec_path))
    if not rec.get("ready"):
        raise SystemExit(f"receipt not ready: {rec_path}")
    clerk = os.path.dirname(os.path.dirname(os.path.dirname(rec_path)))
    d = json.loads(gzip.open(os.path.join(clerk, rec["file"])).read())["payload"]["data"]
    rows = [d["byHash"][str(k)] for k in d["byOrder"]]
    if len(rows) != rec["rows"]:
        raise SystemExit(f"row count differs from receipt: {rec_path}")
    out = []
    for i, r in enumerate(rows):
        vp = r.get("bookVolumePage") not in (None, "", "--/--/--") and r.get("volume") and r.get("page")
        out.append({"docId": str(r["docId"]), "docNumber": str(r.get("docNumber") or "").strip(),
                    "docType": r.get("docType"), "vol": t0(r.get("volume")) if vp else None,
                    "pg": t0(r.get("page")) if vp else None, "recorded": r.get("recordedDate"),
                    "instrument_date": r.get("instrumentDate"), "file": rec["file"], "i": i})
    return out


def main():
    clerk, idx, out = sys.argv[1:4]
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else os.cpu_count()
    os.makedirs(out, exist_ok=True)
    by_num = collections.defaultdict(set)
    by_vp = collections.defaultdict(set)
    for line in open(idx):
        r = json.loads(line)
        p = r["prop_id"]
        for d in r.get("deeds") or []:
            n = d["deed_num"]
            if n and n != "0":
                by_num[n].add(p)
            b, g = t0(d["deed_book_id"]), t0(d["deed_book_page"])
            if b and g:
                by_vp[(b, g)].add(p)
    recs = sorted(glob.glob(os.path.join(clerk, "receipts", "*", "*.json")))
    rows = []
    with ProcessPoolExecutor(workers) as ex:
        for rs in ex.map(page_rows, recs, chunksize=32):
            rows.extend(rs)
    num_count = collections.Counter(r["docNumber"] for r in rows if r["docNumber"])
    st = collections.Counter()
    with gzip.open(os.path.join(out, "rows.jsonl.gz"), "wt", compresslevel=3) as fh:
        for r in rows:
            st["rows"] += 1
            if r["docType"] != "DEED":
                r["unlinked"] = "not-deed"
            else:
                n = r["docNumber"]
                unique_inst = len(n) == 11 and n.isdigit() and num_count[n] == 1
                inst = by_num.get(n, set()) if unique_inst else set()
                vp = by_vp.get((r["vol"], r["pg"]), set()) if r["vol"] else set()
                links = {p: "instrument" for p in inst}
                for p in vp - inst:
                    links[p] = "volume-page"
                if not unique_inst and by_num.get(n):
                    st["short_or_duplicate_number_matches_refused"] += 1
                if links:
                    r["links"] = links
                    st["rows_linked"] += 1
                    st["row_basis_" + ("instrument" if inst else "volume-page")] += 1
                    st["row_property_links"] += len(links)
                elif not unique_inst and by_num.get(n):
                    r["unlinked"] = "non-unique-pre-2000-doc-number"
                else:
                    r["unlinked"] = None  # classified by report.py
            fh.write(json.dumps(r, separators=(",", ":")) + "\n")
    st["clerk_doc_numbers_on_several_rows"] = sum(1 for v in num_count.values() if v > 1)
    json.dump(dict(st), open(os.path.join(out, "join-stats.json"), "w"), indent=1)
    print(json.dumps(dict(st), indent=1))


if __name__ == "__main__":
    main()
