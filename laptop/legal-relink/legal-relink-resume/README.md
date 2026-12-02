# SA legacy legal-description relink: resume kit

Moved from orb thread T-01a218fb (stopped cleanly 2026-11-28 06:40 UTC) to run on utku-laptop.
No login and no bot bypass: it is the public City of San Antonio Legacy Permit Data Portal
(https://legacypermitdataportal.sanantonio.gov/), a Blazor Server app, so it needs a real headless browser.

## State at handoff
- Frozen job list `data/jobs.jsonl`: 12,354 jobs. These are 12,094 pool addresses (one permit per address,
  not in the 200-address sample) and 260 extra #188 holdout permits spread through the list.
- Done: 308 in `data/raw_full.jsonl`, plus the 300 sample records in `data/raw.jsonl`. **12,046 remain.**
- Orb measurements: about 8 s per record, about 690–750 records/h at 2 workers. Zero blocks.
  The only errors were "noresult" (permit numbers that have no search hit), which are recorded as normal results.

## Setup (Python 3.11+; tested with 3.13.5, playwright 1.65.2)
```
cd <base-dir>
python3 -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install playwright==1.65.2
python -m playwright install chromium
```

## Resume the pull
```
python scripts/pull.py --base-dir <base-dir> --workers 2
```
- It skips any job whose permit number is already in `raw.jsonl` or `raw_full.jsonl`.
  Just rerun the same command after a stop or crash, including Ctrl-C.
- Each worker pauses 1.5 s between records.
- It drops to 1 worker on any hard error (exception, record didn't open, no parcel dialog) or on a
  slowdown (median of the last 20 records above 17 s).
- It stops on block or challenge text, or after 3 failures in a row at 1 worker. The log line says
  `STOP ...`. Don't restart automatically after a block; report it.
- Failed jobs are not written, so the next run retries them.
- Output is appended to `data/raw_full.jsonl`, with one receipt per record (time, worker, seconds, sha256)
  in `data/receipts_full.jsonl`. `data/state_full.json` is refreshed every 25 records.
- Ends with `DONE` (exit 0) or `STOPPED ...` (exit 2).

## Score and stage
```
python scripts/analyze.py --base-dir <base-dir>            # counts only, safe to run any time
python scripts/analyze.py --base-dir <base-dir> --stage    # writes <base-dir>/stage/
```
Rules, the same as the sample the coordinator approved:
1. The portal's Related Parcel legal(s) must normalize (`scripts/legal_norm.py`) to exactly one whole-lot key
   `NCB|CB n BLK b LOT l`. A blank block becomes `-`, and `NCB: n BLK: b LOT: l` with colons is accepted.
   Lot parts (IRR/FT/OF/EXC), THRU and multi-lot, ARB, P-tracts, abstracts and replat text all stay unlinked.
2. That key must match exactly one BCAD PID in `data/bcad_legal.jsonl.gz`. This index was built from the
   748,614 BCAD 2026 captures' `Values.LegalDescription`.
3. The BCAD situs street (`data/bcad_situs.jsonl.gz`, from BCAD_Parcels) must match the permit street.
   Directionals, highway words and a trailing suffix are ignored. Two documented renames are allowed
   (AT&T Center Pkwy → Frost Bank Center Dr, Enrique M Barrera Pkwy → Old Hwy 90).
4. A linked address links every pool permit at that address (`data/pool.jsonl.gz` holds the 132,321 pool
   rows, with token and geometry links already removed).
5. A first permit is a PID that is in neither `permit_pids_202.txt.gz` (#202, 384,081) nor
   `part5-first-permit-prop-ids.txt` (4,398, sha c053e011…). If part 5 changes, replace that file.

Outputs in `stage/`:
- `links-sa-legacy-legal.jsonl.gz`: `{ap_number, bcad_prop_id, rule, legal, key, permit_address, bcad_situs, probe_ap, first_permit}`
- `first-permit-prop-ids.txt`
- `holdout.jsonl`: holdout permits against their #188 PID
- `counts.json`
- `review20.jsonl`: 20 random first-permit links (seed 188) for the hand review

Gates before sending the links to T-01a21a84:
- Holdout same-parcel rate ≥ 98%. The Wilson lower bound is reported too.
- All 20 reviewed links pass: same house number (or a plausible lot) and street, and the legal is consistent.
If either gate fails, don't send the links; report to coordinator T-01a2163c. No upload of links, no PR.

Counts at handoff (sample plus 308): 502 pool addresses done, 116 linked (687 permit rows),
39 first-permit properties against #202 plus part 5. 21 were dropped by the street rule. Holdout 46/46
(Wilson lower bound 92.3%).

## Files
- `scripts/`: `pull.py`, `analyze.py`, `rec_js.txt` (the in-page routine), `legal_norm.py`, `addr.py`
  (USPS suffix and directional tables). Plain Python standard library, except Playwright for `pull.py`.
- `data/`: jobs, raw and receipts (sample and full), state, sample and holdout lists, `sample_links.json`,
  the BCAD legal and situs indexes, the #202 and part 5 ID lists.

Raw page text is local working data. Don't publish it.
