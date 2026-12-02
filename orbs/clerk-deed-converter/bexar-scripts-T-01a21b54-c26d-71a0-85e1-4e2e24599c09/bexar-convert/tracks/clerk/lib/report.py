#!/usr/bin/env python3
"""Clerk track report: link counts, unlinked reasons, BCAD deeds with no Clerk match, validation,
output record counts, expected County-group merge changes, and a 200-property spot check that
re-derives every output deed from the raw Clerk pages (not from join.py's output).

Usage: report.py <clerk_dir> <join_dir> <bcad-deed-index.jsonl> <run_out_dir> <report.json> [--sample 200]
"""
import collections
import glob
import gzip
import json
import os
import random
import statistics
import sys
import zipfile
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from join import t0  # noqa: E402

COUNTY = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq"


def iso(mdy):
    try:
        m, d, y = (mdy or "").strip().split("/")
        return date(int(y), int(m), int(d))
    except Exception:
        return None


def unique_inst(n, count):
    return len(n) == 11 and n.isdigit() and count[n] == 1


def main():
    clerk, join_dir, idx, run_out, rep_path = sys.argv[1:6]
    sample_n = int(sys.argv[sys.argv.index("--sample") + 1]) if "--sample" in sys.argv else 200
    rows = [json.loads(l) for l in gzip.open(os.path.join(join_dir, "rows.jsonl.gz"), "rt")]
    bcad = {}
    bcad_req = {}
    for l in open(idx):
        r = json.loads(l)
        bcad[r["prop_id"]] = r.get("deeds") or []
        bcad_req[r["prop_id"]] = r.get("source_http_request")
    num_count = collections.Counter(r["docNumber"] for r in rows if r["docNumber"])

    # ---- links
    rep = {"clerk_rows_total": len(rows)}
    linked = [r for r in rows if r.get("links")]
    by_basis = collections.Counter("instrument" if "instrument" in r["links"].values() else "volume-page" for r in linked)
    pair_basis = collections.Counter(b for r in linked for b in r["links"].values())
    props = collections.Counter(p for r in linked for p in r["links"])
    rep["rows_linked"] = len(linked)
    rep["rows_linked_by_instrument_number"] = by_basis["instrument"]
    rep["rows_linked_by_volume_page_only"] = by_basis["volume-page"]
    rep["row_property_links"] = {"total": sum(pair_basis.values()), "instrument": pair_basis["instrument"],
                                 "volume_page": pair_basis["volume-page"]}
    rep["rows_linked_to_more_than_one_property"] = sum(1 for r in linked if len(r["links"]) > 1)
    rep["max_properties_per_row"] = max(len(r["links"]) for r in linked)
    rep["properties_with_linked_deed"] = len(props)

    # ---- recent-recording cutoff (BCAD posts deeds weeks after recording)
    wk = collections.Counter()
    wk_l = collections.Counter()
    for r in rows:
        d = iso(r["recorded"])
        if d:
            w = d - timedelta(days=d.weekday())
            wk[w] += 1
            wk_l[w] += bool(r.get("links"))
    base = statistics.median(wk_l[w] / wk[w] for w in wk if w.year == 2025 and wk[w] >= 200)
    cutoff = None
    for w in sorted(wk, reverse=True):
        if wk[w] and wk_l[w] / wk[w] < 0.9 * base:
            cutoff = w
        else:
            break
    rep["recent_cutoff"] = {"rule": "newest run of recording weeks whose link rate is below 90% of the 2025 median weekly rate",
                            "median_2025_weekly_link_rate": round(base, 4),
                            "first_week": cutoff.isoformat() if cutoff else None,
                            "weeks": [{"week": w.isoformat(), "rows": wk[w], "linked": wk_l[w], "rate": round(wk_l[w] / wk[w], 3)}
                                      for w in sorted(wk)[-10:]]}
    reasons = collections.Counter()
    unl_out = gzip.open(os.path.join(run_out, "unlinked.jsonl.gz"), "wt")
    for r in rows:
        if r.get("links"):
            continue
        why = r.get("unlinked")
        if not why:
            d = iso(r["recorded"])
            if cutoff and d and d >= cutoff:
                why = "recorded-after-bcad-snapshot"
            elif (r["instrument_date"] or "").strip() == "1/1/1900":
                why = "placeholder-date"
            elif r["vol"]:
                why = "not-in-bcad-deed-history (has volume/page)"
            else:
                why = "not-in-bcad-deed-history (instrument number only)"
        reasons[why] += 1
        unl_out.write(json.dumps({"docId": r["docId"], "docNumber": r["docNumber"], "volume": r["vol"], "page": r["pg"],
                                  "recordedDate": r["recorded"], "instrumentDate": r["instrument_date"],
                                  "page_file": r["file"], "reason": why}) + "\n")
    unl_out.close()
    rep["rows_unlinked"] = sum(reasons.values())
    rep["rows_unlinked_by_reason"] = dict(reasons.most_common())

    # ---- BCAD deeds with no Clerk match (same rule as join.py)
    nums = {r["docNumber"] for r in rows if unique_inst(r["docNumber"], num_count)}
    vps = {(r["vol"], r["pg"]) for r in rows if r["vol"]}
    bm = collections.Counter()
    matched_bcad_rows = 0
    for p, ds in bcad.items():
        for d in ds:
            hit = (d["deed_num"] in nums) or ((t0(d["deed_book_id"]), t0(d["deed_book_page"])) in vps)
            y = (d["date"] or "")[:4]
            era = "no-date" if not y else ("before-2000" if y < "2000" else "2000-or-later")
            bm[("matched" if hit else "unmatched", era)] += 1
            matched_bcad_rows += hit
    rep["bcad_deed_rows"] = sum(bm.values())
    rep["bcad_deed_rows_matched_by_clerk"] = matched_bcad_rows
    rep["bcad_deeds_with_no_clerk_match"] = {"total": sum(v for (k, _), v in bm.items() if k == "unmatched"),
                                             **{era: bm[("unmatched", era)] for era in ("2000-or-later", "before-2000", "no-date")},
                                             "note": "The Clerk capture covers recordings 2000-01-01..2026-11-26; BCAD deed_dt is the "
                                                     "instrument date, so 'before-2000' and many 'no-date' rows are outside the capture."}

    # ---- conversion results
    st = collections.Counter()
    out_counts = collections.Counter()
    err_rows = 0
    for l in open(os.path.join(run_out, "ledger.jsonl")):
        r = json.loads(l)
        st[r["status"]] += 1
        err_rows += r.get("error_rows", 0)
        for k in ("sales_history", "deed", "file", "person", "company", "relationship"):
            out_counts[k] += r.get(k, 0)
    rep["conversion"] = {"properties": sum(st.values()), "status": dict(st), "validation_error_rows": err_rows,
                         "records": dict(out_counts), "run_summary": json.load(open(os.path.join(run_out, "run-summary.json")))}

    # ---- expected merge changes against BCAD's deed-derived records (one sales_history+deed per BCAD row)
    rep["merge_expected"] = {
        "bcad_sales_history_and_deed_replaced": matched_bcad_rows,
        "clerk_sales_history_written": out_counts["sales_history"], "clerk_deed_written": out_counts["deed"],
        "net_sales_history": out_counts["sales_history"] - matched_bcad_rows,
        "file_added": out_counts["file"],
        "clerk_person_written": out_counts["person"], "clerk_company_written": out_counts["company"],
    }

    # ---- spot check: re-derive from raw Clerk pages
    random.seed(20261127)
    valid = sorted(os.path.relpath(p, os.path.join(run_out, "props")) for p in glob.glob(os.path.join(run_out, "props", "*", "*.zip")))
    pick = random.sample(valid, min(sample_n, len(valid)))
    rec_by_file = {}
    raw = {}
    by_num = collections.defaultdict(list)
    by_vp = collections.defaultdict(list)
    for f in glob.glob(os.path.join(clerk, "receipts", "*", "*.json")):
        rec = json.load(open(f))
        rec_by_file[rec["file"]] = rec
        d = json.loads(gzip.open(os.path.join(clerk, rec["file"])).read())["payload"]["data"]
        for k in d["byOrder"]:
            x = d["byHash"][str(k)]
            vp = x.get("bookVolumePage") not in (None, "", "--/--/--") and x.get("volume") and x.get("page")
            g = sorted(p["name"] for p in x.get("parties") or [] if p.get("type") == "grantee" and p.get("name"))
            raw[str(x["docId"])] = (str(x.get("docNumber") or "").strip(), x.get("instrumentDate"),
                                    t0(x.get("volume")) if vp else None, t0(x.get("page")) if vp else None, g, rec["file"])
            by_num[str(x.get("docNumber") or "").strip()].append(str(x["docId"]))
            if vp:
                by_vp[(t0(x["volume"]), t0(x["page"]))].append(str(x["docId"]))
    clerk_num_count = collections.Counter({k: len(v) for k, v in by_num.items()})
    checks = collections.Counter()
    failures = []
    for rel in pick:
        pid = os.path.basename(rel)[:-4]
        with zipfile.ZipFile(os.path.join(run_out, "props", rel)) as z:
            files = {n[5:]: json.loads(z.read(n)) for n in z.namelist()}
        hist = bcad[pid]
        expect = set()
        for d in hist:
            if d["deed_num"] and unique_inst(d["deed_num"], clerk_num_count):
                expect.update(by_num[d["deed_num"]])
            b, g = t0(d["deed_book_id"]), t0(d["deed_book_page"])
            if b and g:
                expect.update(by_vp.get((b, g), []))
        got = {}
        probs = []
        for n, v in files.items():
            if n.startswith("file_"):
                got[v["original_url"].rsplit("/", 1)[-1]] = n[5:-5]
            if "purchase_price_amount" in v:
                probs.append(f"{n} has purchase_price_amount")
        for doc_id, k in got.items():
            if doc_id not in raw:
                probs.append(f"docId {doc_id} not in the Clerk index")
                continue
            num, idate, vol, pg, grantees, pf = raw[doc_id]
            deed, sale = files[f"deed_{k}.json"], files[f"sales_history_{k}.json"]
            if deed.get("instrument_number") != num:
                probs.append(f"deed_{k} instrument {deed.get('instrument_number')} != {num}")
            if vol and (t0(deed.get("volume")) != vol or t0(deed.get("page")) != pg):
                probs.append(f"deed_{k} volume/page differs")
            want = iso(idate)
            if want and want.year > 1900 and sale.get("ownership_transfer_date") != want.isoformat():
                probs.append(f"sales_history_{k} date {sale.get('ownership_transfer_date')} != {want}")
            rq = rec_by_file[pf]
            for rec in (deed, sale, files[f"file_{k}.json"]):
                if rec["source_http_request"]["multiValueQueryString"] != rq["multiValueQueryString"]:
                    probs.append(f"record of deed_{k} has another page's source_http_request")
            for n, v in files.items():
                if n.startswith((f"person_{k}_", f"company_{k}_")):
                    nm = v.get("name") or " ".join(x for x in (v.get("last_name"), v.get("first_name")) if x)
                    if not any(nm.upper().replace(".", "").split()[0] in g.upper() for g in grantees):
                        probs.append(f"{n} '{nm}' is not a grantee of the Clerk row")
        if set(got) != expect:
            probs.append(f"deeds {sorted(set(got) ^ expect)[:5]} differ from the Clerk index re-derivation")
        root_ok = os.path.exists(os.path.join(run_out, "props", rel)) and f"{COUNTY}.json" in files
        if not root_ok:
            probs.append("no County root")
        checks["deeds_checked"] += len(got)
        checks["properties_ok" if not probs else "properties_failed"] += 1
        if probs:
            failures.append({"prop_id": pid, "problems": probs[:10]})
    rep["spot_check"] = {"properties": len(pick), **checks, "seed": 20261127,
                         "checks": ["each written deed's docId is in the raw Clerk index; instrument number, volume/page and "
                                    "instrument date equal the raw row", "each record's source_http_request is the request of the "
                                    "Clerk page holding the row", "each person/company is a grantee of that row",
                                    "the set of written deeds equals the Clerk rows the property's BCAD deed history lists "
                                    "(re-derived from raw pages)", "no purchase_price_amount", "County root present"],
                         "failures": failures[:50]}
    json.dump(rep, open(rep_path, "w"), indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k not in ("recent_cutoff",)}, indent=1)[:6000])


if __name__ == "__main__":
    main()
