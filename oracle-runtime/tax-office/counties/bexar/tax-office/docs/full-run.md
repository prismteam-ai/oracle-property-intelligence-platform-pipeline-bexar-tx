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

## Fallback at 11:33Z and the changed rule (restart 2026-11-26T13:38:24Z)

- What happened: at 11:33:21Z run `multi-exit-1` fell back to direct only, because SOCKS5
  CONNECT failures (reply 4/5) and a reset on dal and atl counted as refusals. These are
  proxy-side errors. PID 24749 then stopped at 11:42:59Z; the operator restarted direct-only
  at 11:45:56Z (`full-w8-resume`, PID 63987, about 41k/h). PID 63987 was stopped with SIGTERM
  at 13:16Z: 130,467 receipts, none torn.
- New rule (operator-approved), in `scripts/full_capture.py`:
  - **Proxy errors** (SOCKS errors, proxy unreachable, connect/TLS failure or timeout before
    any HTTP response): the exit is out for 5 min, then re-checked with am.i.mullvad.net and
    re-added if it works. 3 connect failures within 30 min swap the exit for the next spare
    (checked first). The account is re-queued without using an attempt. Proxy errors never
    count toward the fallback.
  - **Tax Office refusals** (HTTP 429, 403, 5xx, empty or partial page, `An error has
    occurred`): per-exit pause. 3 within 10 min drop the exit. More than one exit refused
    within 10 min → direct only.
  - `progress.json` counts the two kinds separately, per exit and per run
    (`tax_office_refusals`, `http_429`, `proxy_errors`, `proxy_outages`, `other_errors`). It
    also lists `exits_out_proxy_error`, `spares_left` and recent `events`. Receipts carry
    `exit`, `exit_relay` and `exit_ip`.
  - New `--spare` and `--max-minutes` options.
- Relays: the BCAD session uses us-mkc-wg-socks5-001, us-chi-wg-socks5-101 and
  us-txc-wg-socks5-001 (`~/bexar-data/bcad/bridges/`), so none of those is used here.
  Checked through am.i.mullvad.net plus 5 keep-alive fetches (`exits/pool-check-2.txt`):
  us-hou-wg-socks5-001/002 and us-mia-wg-socks5-001 closed the connection without a response
  (not used); 12 others worked.
- Trials, 10 min each, 8 workers per exit, all on the main store:
  | setup | total pages/h | direct p50/p95 s | proxy p50 s | refusals | proxy errors |
  |---|---|---|---|---|---|
  | direct only (13:06–13:16) | 41,232 | 0.50 / 1.72 | – | 0 | – |
  | A: direct + dal3, mkc2, den1 | 59,886 | 0.53 / 2.00 | 2.59–2.82 | 0 | 1 (dal3) |
  | B: A + dal1, dal2 | 62,702 | 0.56 / 2.14 | 3.11–3.81 | 0 | 2 (dal3, den1) |
  From A to B, latency rose on every exit at once for +5% throughput: the server is the
  limit. Kept **direct + 3 proxies**, choosing the three with no errors and the best rates
  in B: mkc2, dal1, dal2. dal3 and den1 had proxy errors and are spares.
- Gzip: the server ignores `Accept-Encoding: gzip`, so pages stay at about 84 KB on the wire.
- Run `full-multi-2`, PID 65452, started 13:38:24Z:
  | exit | relay | exit address |
  |---|---|---|
  | direct | Mullvad tunnel us-hou-wg-001 | 37.19.221.134 Houston, TX |
  | mkc2 | us-mkc-wg-socks5-002 | 23.234.116.146 Kansas City, MO |
  | dal1 | us-dal-wg-socks5-001 | 146.70.211.67 Dallas, TX |
  | dal2 | us-dal-wg-socks5-002 | 146.70.211.3 Dallas, TX |
  Spares, in order: den1, dal3, lax1 (us-lax-wg-socks5-001), atl1, den2 (us-den-wg-socks5-102),
  qas1 (us-qas-wg-socks5-101).
  First 4 min: 69.9k/h (direct 36.3k, mkc2 11.2k, dal1 10.7k, dal2 11.7k), 0 refusals, 0 proxy
  errors. 155,828 done, 592,792 remaining. ETA about 8.5 h, around 2026-11-26T22:10Z.

## Slowdown 14:30–16:52Z and the fix (2026-11-26, 16:52–17:31Z)

Cause, from receipts (15-min buckets per exit), `capture.log`, `progress.json` and the laptop:

1. **Proxy exits benched most of the time.** Proxy errors grew through the afternoon. There
   were 24 outages after 13:38Z: 15 connection resets, 7 "SOCKS5 proxy closed the connection"
   and 2 TLS EOFs, all on connect. Under the rule, one failed connect by any of an exit's 8
   workers benched the whole exit for 5 min, and 3 in 30 min retired the relay. mkc2 (14:55),
   den1 (16:23), dal2 (16:49) and dal3 (16:51) were swapped out. By 16:51 all proxy exits were
   out and only direct was fetching. This coincides with other tracks adding Mullvad SOCKS
   load on the same tunnel: SA-permits on Phoenix from 15:45, BCAD on Chicago from 15:43 and
   McAllen from 16:45. Individually the relays still work: curl through them succeeds, but
   every proxied request now takes 2–11 s, even for example.com.
2. **Direct itself slowed about 20%** from 16:00Z (10:00 in San Antonio): p50 0.52 → 0.63 s,
   about 33–42k/h → 27k/h, with latency up on every exit together. This looks like Tax Office
   business-hours load.
3. Not the laptop: load average 11.7 on 15 cores, the tunnel at about 25 Mbit/s, the capture
   process at 11% CPU. No Tax Office refusals or HTTP 429 at any point; 0 failed.

Changes in `scripts/full_capture.py`:
- A failed proxy connect is retried twice on a fresh SOCKS connection (1 s, 2 s) before it
  counts as a proxy error that benches the exit (`CONNECT_RETRIES = 2`, counted as
  `proxy_connect_retries`).
- `--proxy-workers N` sets the worker count per proxy exit separately from direct
  (`--workers`).
- `~/bexar-data/tax-office/launch.sh <run-id> <direct-workers> <proxy-workers> <exits…> -- <spares…>`
  is the resumable launch command. Spares are in `exits/spares.txt`.

Steps, 5 min each, all resumable on the main store (`exits/trials.txt`). Every step had
0 Tax Office refusals, 0 HTTP 429 and 0 proxy errors:

| step | exits (workers) | total/h | direct/h (p50) | proxy p50 | connect retries / timeouts | kept |
|---|---|---|---|---|---|---|
| baseline 16:57 | direct 8 + dal1, lax1 at 8 (atl1 out) | 33,108 | 28,092 (0.60 s) | 3.9–5.5 s | – / – | – |
| 1 retry | direct 8 + qas1, dal1, lax1 at 8 | 41,316 | 26,662 (0.62 s) | 4.3–5.6 s | 0 / 0 | yes (+25%) |
| 2 | direct 8 + 3 proxies at 16 | 52,381 | 25,325 (0.65 s) | 4.6–5.5 s | 7 / 2 | yes (+27%) |
| 3 | direct 8 + 3 proxies at 24 | 57,398 | 24,383 (0.74 s) | 5.9–7.2 s | 10 / 2 | yes (+9.6%); latency up on all exits |
| 4 | step 3 + qas2 at 24 | 56,021 | 21,270 (0.95 s) | 6.8–8.8 s | 31 / 5 | no (slower, latency up on all) |
| kept, 17:25 | step 3 | 52,941 | 21,549 (0.68 s) | 6.3–6.9 s | 26 / 6 | confirmation |

Step 4 shows the Tax Office server is now the limit, so no more exits or workers were added.
Retried timeouts are not refusals and every one succeeded on retry.

Kept: run `full-multi-4`, PID 55588, started 17:31Z. Direct 8 workers; qas1
`us-qas-wg-socks5-101` (185.156.46.131 Ashburn), dal1 `us-dal-wg-socks5-001` (146.70.211.67
Dallas) and lax1 `us-lax-wg-socks5-001` (23.234.72.35 Los Angeles), 24 workers each. Spares are
in `exits/spares.txt`. `us-sea-wg-socks5-001` was removed from them when BCAD reserved it as
failover; `us-mkc-wg-socks5-001`, `us-chi-wg-socks5-101`, `us-txc-wg-socks5-001` and
`us-phx-wg-socks5-201` are never used here. The exits are recorded in
`/Users/utkuozdil/code/inference-test/.amp/in/oracle-bexar/exits-in-use.txt`.
Restarts: 6 SIGTERM stops (7–32 s each), no torn receipts, no partial pages, nothing re-fetched
except in-flight requests.

Follow-up 17:31–17:46Z. The site kept slowing for every setup (direct p50 0.68 → 1.1 s):

| run | exits (workers) | total/h | direct/h (p50) | notes |
|---|---|---|---|---|
| full-multi-4 17:31 | direct 8 + 3 proxies at 24 | 42,033 | 18,281 (1.09 s) | qas1 out once (1 proxy error after 2 retries) |
| recheck-pw16 17:37 | direct 8 + 3 proxies at 16 | 40,995 | 21,392 (0.92 s) | not ≥5% faster → back to 24 |
| full-multi-5 17:43 (first 3 min) | direct 8 + 3 proxies at 24 | 39,399 | 16,804 (1.11 s) | running, PID 83870 |

Running: `full-multi-5`, PID 83870, the same exits as `full-multi-4`, started with
`~/bexar-data/tax-office/launch.sh full-multi-5 8 24 direct qas1=us-qas-wg-socks5-101 dal1=us-dal-wg-socks5-001 lax1=us-lax-wg-socks5-001 -- $(cat ~/bexar-data/tax-office/exits/spares.txt)`.
At 17:46Z: 364,229 done, 384,391 remaining, 0 failed, 364,359 receipt lines with none torn.
ETA about 9.8 h at the current rate (around 03:30Z on 11-27). At the 53–57k/h this setup
reached at 17:15–17:30Z it would be about 7 h; it should speed up again when Tax Office
business-hours load drops.
