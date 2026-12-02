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

## 6. Proxy exits (2026-11-26, approved by Utku)

Laptop on Mullvad (`us-hou-wg-001`, exit 37.19.221.134). The Tax Office session uses Dallas,
Atlanta and Denver, so BCAD uses:

| exit | relay (`socks_name`) | exit address | provider |
|---|---|---|---|
| direct | us-hou-wg-001 (tunnel) | 37.19.221.134 | — |
| mkc | us-mkc-wg-socks5-001 | 23.234.116.20 (Kansas City, MO) | Tzulo |
| chi | us-chi-wg-socks5-101 | 135.136.54.33 (Chicago, IL) | M247 |
| txc | us-txc-wg-socks5-001 | 79.127.222.195 (McAllen, TX) | DataPacket |

Each exit was checked through am.i.mullvad.net with DNS resolved by the proxy
(`--socks5-hostname`). All four addresses differ. `scripts/start-bridges.sh` repeats the
check and skips an exit that fails or shares an address.

**Elephant CLI 2 and SOCKS.** `prepare` honours `HTTPS_PROXY` with an `http://` proxy only.
`socks5://` is ignored (it silently goes direct), `socks5h://` fails, and `--proxy` is
browser-only. `scripts/socks_bridge.py` is a local HTTP CONNECT listener per exit that
forwards over SOCKS5, sending the host name (remote DNS). TLS stays end to end. `prepare`
runs with `HTTPS_PROXY=http://127.0.0.1:1808x`.

**Trials** (10 min each, rate over minutes 1–10 from receipt times, `scripts/trial_report.py`;
round 2 interleaved because the server's state drifted between runs):

| setup | accounts/h | vs direct 32 | direct s/call | proxy s/call | refusals |
|---|---|---|---|---|---|
| direct 32 (round 1) | 4,853 | — | 2.085 | — | 1 (8 back-offs) |
| direct 32 + 3×8 (round 1, to 11:42:58) | 21,425 | — | 1.134 | 1.65–1.79 | 0 |
| **direct 32 (round 2 baseline)** | **15,233** | 1.00 | 1.075 | — | 0 |
| direct 24 + 3×8 | 17,333 | 1.14 | 1.174 | 1.71–1.85 | 0 |
| **direct 32 + 3×8 (kept)** | **18,633** | **1.22** | 1.312 | 1.89–2.05 | 0 |

- Latency rose on every exit together (direct 1.08 → 1.31 s), as on the Tax Office run: HGO
  is the main limit, so more exits give a modest gain.
- The kept setup clears the 15 % bar with no refusals; direct 24 + 3×8 does not.
- Round 1's baseline came during a slow period (8 back-offs). Round 1's proxy trial was cut
  at 11:42:58 when the session's background wrapper was reaped and took the bridges with it.
  That was a local stop, not a refusal; the fallback rule fired on it as designed. Everything
  long-lived now starts in its own session (`scripts/run_detached.py`).

**Safety rules in `capture.py full --exit ...`:**
- Each exit backs off on its own (30 s doubling to 10 min).
- A refusal is a 429, an empty response or a connection reset/refusal; timeouts and 5xx only
  back off.
- A proxy exit with 3 refusals in 10 min is dropped and its accounts go back on the queue.
- Refusals on more than one exit within 10 min drop every proxy exit (fall back to direct only).
- Every receipt names its `exit`. `progress.json` has an `exits` block with per-exit workers,
  status, done, failed, calls, back-offs, refusals in the last 10 min and s/call over 15 min.

**Restart:**

```bash
scripts/start-bridges.sh
EXITS="direct=direct:32 mkc=http://127.0.0.1:18081:8 chi=http://127.0.0.1:18082:8 txc=http://127.0.0.1:18083:8" scripts/start-capture.sh
```

Plain `scripts/start-capture.sh` runs direct only, at 32 workers. Stop with
`kill -TERM <pid>`: in-flight accounts finish (about 10 s) and ZIPs are written atomically.

**Content case found on the way:** HGO answers 204 for some years `RollHistory` lists (e.g.
103500, 2021–2024). These are retried once, then recorded as `years_unavailable` on the
receipt, and the account is kept.

## 7. Keep-alive client and light mode (2026-11-26)

**Client.** `scripts/capture_http.py` replaces the `prepare` process per flow with one
keep-alive HTTPS connection per worker (gzip accepted). It sends the same requests in the same
order, writes the same ZIP layout and the same receipt fields, and parses integral floats as
integers as Elephant CLI 2 does.
- Byte-identity: 28 pilot accounts and 50 accounts already captured by the CLI run (14 with
  unavailable years, first captured through all four exits) give identical files in every ZIP
  and identical receipts (timing excluded).
- The transformed output of both sets is byte-identical: 78 properties, 13,111 files, 0
  validation errors.
- Per call: about 1.3 s before (CLI, under load) and 0.43 s p50 unloaded with the client.
  Under load the server sets the pace: p50 0.83 s at 32 workers.

**Worker trials** (full detail, direct tunnel):

| workers | minutes | accounts/h | p50 | p95 | 429/403/reset/empty | 502 | 500 |
|---|---|---|---|---|---|---|---|
| 32 | 5.3 | 14,650 | 0.83 s | 2.94 s | 0 | 0 | 0 |
| 64 | 10.4 | 15,932 | 0.71 s | 2.61 s | 0 | 59 | 25 |
| 48 (stopped early) | 3.2 | 23,611 | 0.77 s | 2.66 s | 0 | 0 | 2 |

**Light mode** (`capture_http.py --mode light`). The 2026 detail (with `RollHistory`) and the
deed history are captured as before. For the other roll years 2021–2025 the capture calls
`property-taxing-jurisdiction-and-rate?PropertyId=&Year=` (~4 KB) instead of
`property-detail-data` (12–15 KB). Every receipt has `"mode": "full"|"light"` and, for light,
`"light_years"`. CLI-era receipts have no `mode` (= full).

**Light-mode trial and the setting kept.**

| setup (32 workers, direct) | minutes | accounts/h | p50 | p95 | errors |
|---|---|---|---|---|---|
| full detail, keep-alive | 5.3 | 14,650 | 0.83 s | 2.94 s | 0 |
| light, keep-alive | 10.4 | 20,308 (1.39×) | 0.62 s | 2.09 s | 0 (24,157 answers, all 200) |

Light mode clears the 15 % bar with no more errors, and parity passed, so it is kept.

**Running setup** (`scripts/start-capture.sh`, default since 2026-11-26 14:16 UTC):
`capture_http.py full --mode light --steps 32,24,16 --spare mkc=127.0.0.1:18081 --spare
txc=127.0.0.1:18083 --spare chi=127.0.0.1:18082`, on the direct tunnel.
- Step-down: 3 refusals (429, 403, reset/refused, empty probe) within 10 min drop the
  workers 32 → 24 → 16.
- Failover: if refusals at 16 persist through back-off for more than 10 min, the whole run
  moves to the first spare exit that passes am.i.mullvad.net, at 8 workers (the count
  measured for a proxy exit). Every 30 min it tries one request on the direct tunnel and
  moves back when it answers. Spares come from `start-bridges.sh`: Kansas City
  23.234.116.20, McAllen 79.127.222.195, Chicago 135.136.54.33; not used by another track.
- Every switch and step-down is logged in `backoff.jsonl` and listed in `progress.json`
  (`switches`, `stepdowns`, `route`, `latency` with p50/p95 and answer counts).
- Lock: `capture.py` and `capture_http.py` both take `capture-run.lock` in the data directory.
  A second capture refuses to start: at 13:52 UTC a CLI `capture.py` was started from outside
  this session next to the trial and 146 accounts were captured twice.

## 8. Note for the conversion runner (~/code/oracle-bexar-convert) — BCAD input layout change

Not edited from here; this is what its BCAD track config needs.

1. **Mixed capture layout.** `~/bexar-data/bcad/captures/<id[-3:]>/<id>.zip` now holds two
   layouts. The ZIP decides, not the receipt:
   - full: `<id>.json` keys `detail_<y>` (each roll year) + `deeds`;
   - light: `detail_2026` (or `detail_2027` for 2027-only accounts) + `rate_<y>` for
     2021–2025 + `deeds`. `rate_<y>.response` is the list of per-unit rows (`prop_id`,
     `sup_yr`, `entity_cd`, `entity_file_as_name`, `tax_rate`, `taxable_val`, `assessed_val`,
     `freeze_ceiling`, `use_freeze`, …).
   146 accounts were captured by both a CLI run and a light trial at 14:03–14:05 UTC; the
   ZIP on disk is the last one written and is valid either way. If you read receipts, take
   the last line per `request_identifier`.
2. **Converter.** Use the current `skills/use-oracle/runtime/counties/bexar/bcad/transforms/`
   (`data_extractor.js`, five-script bundle). It reads both layouts. For a light year:
   - values come from the current detail's `RollHistory` (`MarketValue`, `AssessedValue`,
     `LandValue`, `ImprovementValue`, `HomesteadCap`, `AgUseValue`);
   - per-unit lines, taxable values, rates and freeze come from `rate_<y>`;
   - the tax record, its lines and its jurisdictions cite the `rate_<y>` request.
   Full-detail output is byte-identical to before (pilot check).
3. **New pre-transform step for light inputs:** `scripts/attach_taxoffice.py <inputs>
   ~/bexar-data/tax-office <out>`.
   - It adds `taxoffice_levy` (the Tax Office track's recorded request + the levy page HTML)
     so light years get exemption codes. It reads the Tax Office files only.
   - Order: `swap_seeds.py` (published seeds) → `attach_taxoffice.py` → `elephant-cli transform`.
   - Light inputs without a page get no exemption type for 2021–2025. The converter warns with
     the count, and the step's summary counts `no-page`.
   - Run it after the Tax Office track has covered the account, or re-run it later; it is
     idempotent.
4. Tax Office codes mapped:
   - `HOM` → Homestead, `O65` → Senior;
   - `DIS`/`DP`/`VET`/`VTX`/`DRH`/`DV*` → Wid/Vet/Dis; `VTX` and `DRH` are inferred from
     side-by-side years, see the converter comment;
   - `CAP`, `NCAP` and `DEF` are not exemptions and are ignored;
   - others (e.g. `IRE`, `EXXV`) stay unmapped, as BCAD's `EX-XV` does.

**Parity (30 accounts captured with full detail; homestead, over-65 freeze, totally exempt,
disabled veteran, multi-unit, commercial, short history, 2 ag, 1 mobile home; `tax_parity.py`).**
- 180 tax records, 1,260 per-jurisdiction lines and 210 jurisdictions; non-tax files
  byte-identical.
- Every value field equal: market, assessed, land, building, cap loss, ag, all taxable values,
  rates, freeze, yearly tax, millage, exemption amounts.
- Differences:
  - provenance: light years cite the light request (143 tax, 1,001 lines, 210 jurisdictions);
  - 7 more tax years (+49 lines) in light: 140792 2021–2025 and 143741 2021–2022, where the
    detail call answers 204 for years `RollHistory` lists and the light call answers;
  - 28 `exemption_type` lines in 4 account-years, where the sources disagree:
    - 152023 2024: BCAD HS vs Tax Office `IRE`;
    - 152399 2024–2025: BCAD HS vs Tax Office none;
    - 152332 2023: BCAD DP+HS, so two types and none set, vs Tax Office one type;
  - 5 of 150 light years had no Tax Office page (1 account).

## 9. Speed-ups tried on the light-mode baseline (2026-11-26 14:30–15:35 UTC)

Baseline: light mode, keep-alive, 32 workers, direct: 20,308 accounts/h, p50 0.62 s, 0 errors
(19,644/h in the 15 min just before these trials). Rule: keep only if at least 10 % faster with
no new errors.

| trial | setup | accounts/h | vs 20,308 | p50 | errors | kept |
|---|---|---|---|---|---|---|
| A | HTTP/2 (BCAD offers h2) | — (4 workers: p50 0.86 s vs 0.50 s on h1) | — | worse | 12 stream resets / 205 requests | no |
| A | compression | BCAD never compresses (gzip/br sent, no Content-Encoding) | — | — | — | nothing to change |
| B | adaptive workers 32→40→48→56 | 23,120 over 15 min; windows 19,704 / 23,040 / 26,604 | 1.14× (48: 1.31×) | 0.60–0.68 s | 0 (5 HTTP 500 in one 3-s blip, retried) | yes |
| C | direct 32 + Chicago 8 + McAllen 8 | 24,573 (direct 17,733, txc 3,493, chi 3,346) | 1.21× | 0.70 / 0.82 / 0.86 s | 0 | no: 48 direct workers (B) gave 26,604 |
| D | 32 workers, rest-year calls sent together | 33,566 | 1.65× | 0.744 s | 0 (38,794 answers all 200) | yes |

- A: the pool already matches the workers (one keep-alive connection per worker). HTTP/2
  gives byte-identical files but BCAD resets streams, so h1 stays (`--transport h2` exists, off).
- D sends the same 7 calls; files and receipts are byte-identical to sequential (20 accounts).
  It puts ~2.3 requests in flight per worker, so with D the worker cap is 64 (~150 in flight)
  instead of 96, and the controller's p50 baseline is D's own 32-worker p50, 0.744 s.

**Running setup** (`scripts/start-capture.sh`, since 15:17:59 UTC, PID in progress.json):
`capture_http.py full --mode light --parallel-years --adaptive --workers 32 --adapt-cap 64
--base-p50 0.744 --spare mkc=127.0.0.1:18081 --spare txc=127.0.0.1:18083 --spare chi=127.0.0.1:18082`.
- Controller, every 5 min:
  - +8 workers when there are no 502/503/504/429/403/reset/refused/timeout and p50 is ≤ 120 %
    of 0.744 s;
  - −8 on 1–2 errors (floor 16);
  - back to 32 and a 15-min hold on 3+ errors;
  - hold otherwise.
- `progress.json` → `workers`, `adaptive.last_change`, `adaptive.last_window`,
  `adaptive.changes`. Every window is logged in `backoff.jsonl`.
- Failover as before: refusals at the floor persisting > 10 min move the run to a spare exit.
- First 15 min: 35,964 accounts/h (windows: 32 → 31,272, 40 → 36,564, 48 → 40,044), workers
  32 → 40 → 48 → 56, no steps down, 2 isolated HTTP 500 (retried), ETA ~18–19 h.

**For the conversion runner:**
- Transform at scale with `elephant-cli transform --offline`. Each online transform fetches
  the lexicon manifest; on a 2,000-account check run 6 at a time, 607 failed with "Failed to
  load schema manifest from Elephant Network (http status: 502)". Offline (schema cache in
  `~/.elephant-cli/schema-cache`) all of them transform, with output byte-identical to online.
- Of the 2,000, 1,393 transformed on the first pass and validate with 0 error rows; 546
  more on retry and the last 61 offline.
- Captures made with `--parallel-years` have the same layout as light mode (section 8).

## 10. County gap first, alongside the main run (2026-11-26 15:43 UTC on)

The 38,650 BCAD accounts not yet in Atlas (`account-list/in-list-not-published.txt`) are captured
by a second run, `scripts/start-gap.sh`, with the same mode and layout as the main run.

**Gap run.** `capture_http.py full --tag gap --only in-list-not-published.txt --mode light
--parallel-years --adaptive --workers 32 --adapt-cap 64 --adapt-floor 16 --adapt-step 8 --tolerate 2
--home chi=127.0.0.1:18082 --spare txc=127.0.0.1:18083`.
- Home exit Chicago 135.136.54.33 (checked through am.i.mullvad.net at start); failover McAllen.
- Own files: `capture-run-gap.lock`, `progress-gap.json`, `receipts-gap.jsonl`,
  `failed-gap.jsonl`, `backoff-gap.jsonl`.

**Main run.** Same command as before, plus `--defer in-list-not-published.txt --yield-lock
capture-run-gap.lock --yield-cap 32` (`scripts/start-capture.sh` adds them while the gap list exists).

**No double work, no corrupt files.**
- Disjoint work: the gap run takes only gap ids. The main run puts gap ids at the end of its
  queue and skips them while the gap run holds its lock. Before each account it also skips any
  account whose ZIP exists (captured by the other run since its queue was built).
- Temp files carry process and thread ids (`<id>.zip.<pid>.<tid>.tmp`); ZIPs appear only by an
  atomic rename.
- `receipts.jsonl` is shared, because the conversion runner tails it to find BCAD work. Every
  append is one whole line under an exclusive flock on `receipts.jsonl.lock`. The gap run also
  writes `receipts-gap.jsonl`. The 2,847 gap receipts written before the shared file was in place
  were backfilled once under the same lock.
- Progress files are separate (`progress.json`, `progress-gap.json`), each written via a
  per-process temp file and an atomic rename.

**The gap goes first.**
- While the gap run is alive the main run's ceiling is 32 workers. Its controller drops 8 on any
  error in a window.
- The gap run holds on 1–2 errors and drops only on 3+.
- When the gap run's queue is empty it exits and releases its lock. The main run's next window
  sees that, the ceiling returns to 64, and it climbs +8 per clean window. This was tested with a
  held lock: 4 → 2 while held, then 2 → 4 → 6 after release.
- If any gap account fails, it stays deferred in the main run's queue and the main run takes it
  after the gap run has finished.

**Conversion runner.** It has no priority option: it converts BCAD accounts in receipt order from
`receipts.jsonl`, so gap accounts are converted as soon as the gap run captures them. It was
caught up with 2,227 gap accounts converted at 15:58 UTC. Not restarted.

| time (UTC) | gap workers | gap /h | main workers | main /h | errors |
|---|---|---|---|---|---|
| 15:43–15:55 (gap fixed 16) | 16 | 14,345–16,200 | 32 → 48 | 37,800–38,800 | 0 |
| 16:11–16:21 (gap adaptive) | 32 → 40 → 48 | 31,795 | 32 (yielding) | 32,535 | 1 HTTP 500 (gap, retried) |

## 11. One run per exit (2026-11-26 16:40–17:16 UTC)

- Live control: `control[-<tag>].json` `{"workers": N}` pins a run's workers at once,
  `{"workers": null}` releases it.
- Runs are decoupled: no yield ceiling, each adapts to its own errors.
- Disjoint shares of the main run's remaining accounts (`account-list/share-<tag>.txt`). The
  main run defers each share to that run's lock (`--defer-to`) and takes leftovers when the
  owner is gone.
- `bcad_summary.py` writes `progress-combined.json`; `progress.json` embeds it as `bcad_total`.
- Exits in use are recorded in `inference-test/.amp/in/oracle-bexar/exits-in-use.txt`. The BCAD
  failover is now Seattle `us-sea-wg-socks5-001` (138.199.43.92).

| step | runs (exit: workers at start) | combined /h | errors |
|---|---|---|---|
| 0 | direct 24 + Chicago gap 32 (both holding after the 16:28 burst) | 45,432 | 1 |
| 1 | decoupled: direct 40 + Chicago gap 40 (both rose to 48) | 75,456 | 0 |
| 2 | + McAllen share 40 (direct 56, Chicago 56, McAllen 48) | 94,848 | 0 (3× HTTP 204 on one retired account) |
| 3 | + Kansas City share 40 | 101,760 (+7 %) | 138× 502, 5× 500 at 16:59 on all four exits at once: reverted |
| 4 | back to 3 exits (all holding after the burst; the gap run sat out a 10-min back-off) | 76,752 | 1 |

- 502 bursts at 16:28 and 16:59 hit every exit in the same minute. That fits a server-wide
  limit or a periodic event at BCAD, not a per-IP limit. The bursts came at different totals
  (88 and ~200 workers).
- Bug fixed after 17:10: an `AttributeError` from `http.client` (a connection dying mid-read)
  escaped `Client.get` and ended the worker thread. 2 threads died in the main run; their
  accounts had no ZIP or receipt and are captured later. It is now handled as a reset.
- 17:11–17:16 UTC: the Amp runner stopped these runs gracefully. It then started its own gap
  runs (`gapd` direct, `gapx` McAllen; `share-gapd.txt` / `share-gapx.txt`). This session's
  Chicago hand-over watcher was stopped so it does not start runs behind that.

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
