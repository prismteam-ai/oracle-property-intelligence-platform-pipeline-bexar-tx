# Bexar BCAD — full collection notes (2026-11-26)

Catalog notes for the BCAD track, kept here instead of the shared
`docs/bexar-sources.yaml` while other sessions edit it. CLI: Elephant CLI 2
`2.0.0-alpha.0`, build `94db3af645d575a43462f3249978415585a271f0` (a copy at
`~/bexar-data/bin/elephant-cli`, same SHA-256 as `/tmp/bexar-cli/elephant-cli-2/elephant-cli`).
Egress: the operator-approved US VPN (Houston, AS212238), one connection.

## 1. Calls per account

| roll years on the account | accounts (pilot) | before | after |
|---|---|---|---|
| 2021–2026 (6) | 21 | 9 | 7 |
| 5 | 2 | 8 | 6 |
| 4 | 1 | 7 | 5 |
| 3 | 1 | 6 | 4 |
| 2027 only | 3 | 5 | 3 in pilot mode; none in the full run (see §4) |
| **mean, 28 pilot accounts** | | **8.32** | **6.21** |

- Before: probe (detail current year + deeds) **and** a full flow that fetched the current
  year's detail and the deeds again (plus, earlier, `property-taxing-jurisdiction-and-rate`
  per year).
- After (`scripts/capture.py`): the probe's two responses are kept; the second flow asks only
  for the other roll years in `RollHistory`. The transform input is the union, keyed
  `detail_<year>` ascending then `deeds`.
- Nothing else is redundant. Each prior year's detail is the only source of that year's
  exemption codes and per-entity taxable values, rates and freeze ceilings. `RollHistory`
  carries values only, and the rate endpoint lacks exemptions and values.
- Proof: the 28 pilot accounts recaptured with the new flow and transformed with the same
  converter give **byte-identical** output to the pilot (`diff -rq`, 4,625 files), and 0
  validation errors.
- Full-run trial (128 accounts, 32 workers): 7.00 calls/account, 1.61 s/call under load
  (0.8 s unloaded; `prepare` adds nothing measurable over the two requests).

## 2. Throughput and ETA

- 32 workers (the measured safe rate). Each `prepare` runs its requests one after another.
- First minutes of the full run: ~13,400 accounts/h → **~56 h** for 748,620 accounts
  (live figure in `~/bexar-data/bcad/progress.json`). At the earlier 8–9 calls the same rate
  is ~64–72 h.
- Back-off: HTTP 429, a timeout, a connection reset or a 502/503/504 pauses every worker
  (30 s, doubling to 10 min). An empty 2xx body pauses everyone only when 3+ accounts get one
  within 2 min; otherwise that account retries alone 3 times and is recorded as failed. HGO
  answers 204 for a retired id every time, so one such id must not stall the run. Every
  event is logged in `backoff.jsonl`.

## 3. Running capture

- Start or resume: `skills/use-oracle/runtime/counties/bexar/bcad/scripts/start-capture.sh`
  (skips every account whose ZIP exists; refuses to start a second copy).
- Output: `~/bexar-data/bcad/captures/<last 3 digits>/<id>.zip`. That is the prepare layout:
  `<id>.json` plus account-list `parcel.json`/`address.json`.
- Also written: `receipts.jsonl` (calls, years, bytes, sha256), `failed.jsonl`,
  `backoff.jsonl`, `progress.json` (every 60 s: done, failed, remaining, rate per hour over
  15 min and overall, ETA) and `capture.log`.
- Stop: `kill <pid in progress.json>`. ZIPs are written to `.tmp` and renamed, so a stop
  never leaves a half capture.
- Kept out of `/tmp`, which macOS clears on reboot, and run under `caffeinate -is` so the Mac
  does not sleep.

## 4. Account list and reconciliation

Built by `scripts/account_list.py`: 3,880 neighborhood codes × `advanced-search-zip`, taxYear
2026 (591 s) and 2027 (354 s), 16 workers, 0 retries. Raw exports (the receipts) are in
`~/bexar-data/bcad/account-list/raw/<year>/<code>.json`; `accounts.csv` keeps id, geo id,
type, situs, neighborhood, years (no owner names). Full figures:
`~/bexar-data/bcad/account-list/reconciliation.json`.

| | count |
|---|---|
| export rows 2026 (accounts repeat 1–2×) | 1,492,883 |
| **distinct BCAD accounts** (730,449 Real + 18,171 Mobile Home) | **748,620** |
| BCAD 2026 roll, Real + Mobile Home (certified totals) | 752,257 |
| **short of the roll** | **3,637 (0.48 %)** |
| published distinct positive BCAD ids | 723,651 |
| in both | 709,970 |
| in the account list, not published (BCAD-only; seeded from the list) | 38,650 |
| **published, not in the account list** | **13,681** |

- **The search ignores `taxYear`.** The 2027 export equals the 2026 one, and no account
  exists only on the 2027 roll. Accounts created after the 2026 roll (e.g. 1462199,
  1462554) are not in HGO's search index at all. A free-text search by their id returns 0,
  and one of their neighborhood codes (95920) is not in `neighborhood-types`.
- In the speed probe's GIS sample, every published id missing from the list was a 2027-only
  account (104) or a retired id answering 204 (20). Applied to the 13,681, that suggests
  about 11.5 k new 2027-only accounts and 2.2 k retired ids. This is an estimate; it is
  not measured on the 13,681.
- The 3,637 short of the roll are not explained yet. Candidates: accounts on neighborhood
  codes missing from `neighborhood-types`, or accounts the search index hides.
- Published properties that BCAD cannot represent: 5,466 on placeholder ids ≤ 0, and 3 on id
  9999 (16 ids carry several published properties).

## 5. Parcel shapes

- Published County group: 729,267 shapes on 729,119 properties (724,003 on positive ids,
  5,264 on placeholder ids).
- `../merge/published_shapes.py` exports them from the published table parts (geometry
  `bafybeidcbhzwbgd6gsyvv75krazzrkcfh23c7uqygfxtq4uvfhieifyz5y`, parcel_has_geometry
  `bafybeicarrk45lstbx326cbn7ksxhxuw4buiui6cdxiokrq3jhakmdggly`, parcel
  `bafybeifefcvalduxygf4w4yrdsr42o7hcaril5cqcllap2iafydjiludrq`) to
  `~/bexar-data/atlas/published-shapes.jsonl`: all 729,267 rows, each joined to its parcel.
- `../merge/merge_county.py` writes each shape onto the property whose seed parcel matches
  (id and seed request), linked by `parcel_has_geometry`.
- Checked by hashing: 25/25 random shapes and links reproduce their published CIDs, as does
  348368 in the test.
- Shapes whose property has no BCAD output are listed in `merge-report.json`, never dropped
  silently.

## Next steps and decisions

- **Seeds at transform time.** For the 709,970 accounts in both, swap the account-list seed
  for the published Atlas `parcel`/`address` records, so the property CID stays the
  published one; this needs the published address and address_has_parcel parts. The 38,650
  BCAD-only accounts keep the account-list seed.
- **2027-only accounts** (~11.5 k est.) cannot come from the account list. Options:
  - enumerate them through detail-by-id (an id sweep);
  - take them from a BCAD PIA export;
  - accept the GIS id list as the source for this subset only (the current rule says never
    from GIS).
- **Published properties BCAD does not cover** (13,681 published-only ids, 5,466 placeholder
  ids, 3 on id 9999): a replacement County archive must carry them forward unchanged, or it
  drops their shapes and records. The merge step does not do that yet.
