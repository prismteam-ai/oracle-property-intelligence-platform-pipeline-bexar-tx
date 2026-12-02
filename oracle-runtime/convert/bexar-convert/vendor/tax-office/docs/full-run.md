# Bexar Tax Office — full capture (started 2026-11-26)

Group decision: collect the Tax Office yearly tax for 2003–2020 for every BCAD account
(BCAD covers 2021–2026; those years are not re-collected or written here).

## What is fetched

- One GET per account: `reports/jurisdictiondetail.jsp?can={CAN}&ownerno=0`. It is the only
  page with the 2003–2020 levy, market value and exemption codes. `showdetail2.jsp` (current
  year only), payments and receipts are not fetched.
- CAN = BCAD Geographic ID without dashes. Accounts come **only** from the BCAD account list
  `~/bexar-data/bcad/account-list/raw/2026/<neighborhood>.json`, never from GIS. All rows seen
  carry a `NNNNN-NNN-NNNN` Geographic ID, with one per Property ID.
- Egress: the one operator-approved VPN connection (US, Houston, AS212238). No extra connections.

## Runner

`scripts/full_capture.py` (Python stdlib only, threads, keep-alive HTTPS per worker):

```bash
nohup python3 -I skills/use-oracle/runtime/counties/bexar/tax-office/scripts/full_capture.py \
  --accounts ~/bexar-data/bcad/account-list --out ~/bexar-data/tax-office --workers 8 --run-id full-w8 \
  > ~/bexar-data/tax-office/full-run.out 2>&1 < /dev/null & disown
```

- Store: `~/bexar-data/tax-office/pages/<can[0:3]>/<can[3:6]>/<can>.html.gz` (full page as
  received, gzipped, about 16 KB) plus `receipts/receipts-<run>.jsonl`: status, HTTP status,
  attempts, seconds, bytes, sha256, page path, fetched_at, and the exact `source_http_request`.
- Resume: on restart, accounts with a READY or NO_ACCOUNT receipt are skipped and FAILED ones
  are retried. `capture.lock` holds the pid, and a second start refuses while it is alive.
  Restart with the same command and a new `--run-id`.
- Follow: the account-list directory is rescanned every 60 s and new neighborhoods are queued.
  The list counts as complete when it has as many files as `neighborhood-types.json` has codes.
  The run exits when the list is complete and the queue is empty.
- Readiness: `Account No.:` + CAN, the `Tax Levy` header, and the ACT content markers.
  `Invalid account` → NO_ACCOUNT (no retry).
- Backoff: HTTP 429/5xx, timeouts, connection errors, pages under 2 KB, partial pages, and
  `An error has occurred` are retryable. Each account gets up to 6 attempts with exponential
  backoff. A shared cooldown pauses every worker after any error: 5 s, doubling while errors
  repeat within 2 min, up to 300 s, and `Retry-After` is honoured. After 6 attempts the
  account is FAILED and retried on the next start.
- Progress: `~/bexar-data/tax-office/progress.json`, rewritten every 60 s. It holds done,
  ready, no_account, failed, remaining, in-flight, rate per hour (last 10 min and whole run),
  latency p50/p95, ETA for known accounts, and ETA for the expected total. Until the list is
  complete, the expected total is max(known, 752,257 R+MH accounts). Events go to
  `capture.log`.

## Speed check (2026-11-26, one connection)

300 new accounts per step, all READY, no retries, no HTTP 429, no refusals:

| workers | pages/h (fetch window) | p50 s | p95 s | max s | failures |
|---|---|---|---|---|---|
| 1 (smoke, 5) | – | 0.36 | 0.51 | – | 0 |
| 4 | 34,839 | 0.37 | 0.59 | 3.42 | 0 |
| 6 | 49,091 | 0.39 | 0.64 | 1.62 | 0 |
| 8 | 63,529 | 0.38 | 0.97 | 2.58 | 0 |

Chosen: **8 workers**, the fastest step with no failures. p95 starts to rise at 8, and the
earlier probes (no keep-alive) saw a stall at 8, so the shared cooldown stays on. If
`progress.json` shows retries or 429s climbing, restart with `--workers 6`. Keep-alive is
the main gain: earlier probes paid about 1.5 s per page for a new TLS connection each time;
these pay 0.37 s.

The 905 speed-check pages all parse (0 without year rows, 12,814 year rows in 2003–2020).
First years printed: 1995–2025.

## After the capture

- Transform input per account: cut the page between the ACT content markers (the trim rule
  in `scripts/capture.py`), add `published_property`, `parcel.json` and `address.json` from
  the published tables (`scripts/seed_from_atlas.py`), then run the converter
  (`transforms/data_extractor.js`) and `elephant-cli validate`.
- Blocker for that step: about 28.6k BCAD accounts have no published GIS seed or property.
  They need new seed rows (the parcel decision in `bexar-sources.yaml`) before their Tax
  rows can attach to a property.
- NO_ACCOUNT receipts (accounts not on the Tax Office roll) get no Tax rows.

## Launch (2026-11-26T10:48:31Z)

- PID 21652, run id `full-w8`, 8 workers. The account list was complete during the first
  minute: 3,880/3,880 neighborhoods, 748,620 distinct accounts.
- First two minutes: 2,915 done (including the 905 from the speed check), 0 failed, 0 retries,
  0 HTTP 429. 57.6k pages/h, p50 0.40 s, p95 0.98 s. ETA about 13 h, so it should finish
  around 2026-11-27T00:00Z if the rate holds.

## Multi-exit restart (2026-11-26T10:59:50Z, operator-approved Mullvad SOCKS5)

- Stop: PID 21652 ignored SIGINT (background job), so it was stopped with SIGTERM at 10,803
  receipts. No torn receipt lines and no partial page files; its in-flight accounts are
  re-fetched. The new runner handles SIGTERM/SIGINT and stops cleanly.
- Exits, each checked through itself against am.i.mullvad.net, with distinct addresses:
  | exit | route | exit address |
  |---|---|---|
  | direct | Mullvad tunnel us-hou-wg-001 | 37.19.221.134 Houston, TX |
  | dal | us-dal-wg-socks5-001.relays.mullvad.net:1080 | 146.70.211.67 Dallas, TX |
  | atl | us-atl-wg-socks5-001.relays.mullvad.net:1080 | 45.134.140.131 Atlanta, GA |
  | den | us-den-wg-socks5-101.relays.mullvad.net:1080 | 37.19.210.2 Denver, CO |
  Checked and spare (not used): us-mkc-wg-socks5-001 23.234.116.20 Kansas City (slowest
  first fetch), us-txc-wg-socks5-001 79.127.222.195 McAllen, us-chi-wg-socks5-101
  135.136.54.33 Chicago. The relay list is from api.mullvad.net/www/relays/wireguard/ (`socks_name`).
- Runner: `scripts/full_capture.py` with `--exit direct --exit dal=… --exit atl=… --exit den=…`,
  `--workers 8` per exit, `--run-id multi-exit-1`. It uses a stdlib SOCKS5 client in socks5h
  mode (the hostname is resolved by the proxy). Each receipt now carries `exit` and `exit_ip`.
- Politeness:
  - Each exit pauses on its own after any error.
  - Refusals (429, 403, refused/reset connections including SOCKS CONNECT failures, empty
    pages) are counted per exit. 3 within 10 min drop that proxy exit.
  - Refusals on more than one exit within 10 min drop every proxy exit and fall back to direct.
  - Direct is never dropped, only paused.
  - Per-exit counts, rates and latency are in `progress.json` under `exits`.
- First 10 minutes (to 11:10:54Z): 15,830 accounts, 0 failed, 0 HTTP 429, 0 empty, 1 refusal
  (atl, SOCKS reply 4 host unreachable, recovered after a 5 s pause). Rates over the last 10 min:
  | exit | pages/h | p50 s | p95 s |
  |---|---|---|---|
  | direct | 43,500 | 0.47 | 1.65 |
  | dal | 14,322 | 1.83 | 4.38 |
  | atl | 12,864 | 1.91 | 4.63 |
  | den | 12,780 | 1.98 | 4.79 |
  | **total** | **83,466** | 0.82 | 3.78 |
  This is up from about 58k/h on direct alone. Latency rose on every exit as the run went on
  (direct p95 0.98 → 1.65 s), which suggests the Tax Office server, not one exit, is the limit
  at 32 concurrent connections. If refusals appear on more than one exit, the runner falls
  back to direct by itself.
- ETA: 721,987 remaining at 83.5k/h ≈ 8.7 h, finishing about 2026-11-26T19:50Z.
