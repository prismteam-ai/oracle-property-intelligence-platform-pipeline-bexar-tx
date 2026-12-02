# Bexar County Clerk deed index — full day-page collection (stage 1)

Started 2026-11-26 13:42 +03. Scope: every recording day 2000-01-01 → 2026-11-26
(9,827 days), department RP, doc-type umbrella DEED, newest day first. Collection only.
Linking happens later, by joining these rows to BCAD deed histories (see
`bexar-clerk-findings.md`). There is no deed-by-deed search. Nothing is hashed, uploaded,
published, written to Persist, committed or pushed.

## Runner

`tools/capture-days.mjs`. It uses the approved browser profile (`tools/profile.mjs`), one
results page per fresh context and one browser per worker, restarted every 200 days.

```bash
cd skills/use-oracle/runtime/counties/bexar/clerk/tools
PLAYWRIGHT_NODE_MODULES=<dir containing playwright> nohup node capture-days.mjs \
  --out ~/bexar-data/clerk --from 2000-01-01 --to 2026-11-26 --workers 3 --order desc --label full \
  > ~/bexar-data/clerk/capture-full.out 2>&1 < /dev/null & disown
```

- **Pages per day:** offset 0, then 250, 500 and so on until `numRecords` is covered. A day
  with 0 records is valid and done.
- **Readiness per page:** a `FETCH_DOCUMENTS_FULFILLED` frame arrives, every row is on the
  requested day, and rows = min(numRecords − offset, 250). Anything else is a failure:
  `http-429`, `no-frame`, `short-page` or `rows-out-of-range`.
- **Resume:** a day with `days/<YYYY>/<YYYYMMDD>.json` is skipped. A page with a ready
  receipt is not fetched again. A lock file (`capture.lock`, holding the PID) stops a
  second copy from running. Re-run the same command after a stop or crash; failed days
  are retried then.
- **Backoff (from pilot 1):**
  - Any failed page pauses all workers, starting at 30 s and doubling up to 10 min; the
    page is retried, up to 6 attempts.
  - 3 failures among the last 20 pages lower the active workers by 1 (minimum 1).
  - 150 clean pages in a row raise them by 1 (maximum 3, hard cap).
  - Each worker waits 0.5–1.5 s between pages.
- **Output** under `~/bexar-data/clerk/`:
  - `pages/<YYYY>/<YYYYMMDD>-o<off>.json.gz`: the websocket frame with `authToken` removed
  - `receipts/…json`: request, first status, sha256, rows, numRecords
  - `days/`, `failed/`, `events.log` (one line per page attempt)
  - `progress.json`, updated every 60 s: days done/remaining/failed, pages done, 429 and
    empty counts, active workers, and rate per hour over the last 30 min. ETA is
    `days_remaining / days_per_hour`.

## Tests before the run

- **Smoke test** (scratch dir, 1 worker): 2025-05-05 (424 deeds, 2 pages) and 2019-01-21
  (0 deeds) completed.
- **Resume test:** after deleting a day marker, the re-run fetched 0 pages and rewrote the
  marker from the receipts.

## Speed check (2026-11-26, 3 workers, US VPN Houston, one connection)

The check used 30 days spread over 2000–2026: one random weekday per year, plus weekends
in 2003, 2015 and 2024 (`~/bexar-data/clerk-speed-days.txt`). The pages went into the
real store, so the full run skips those days.

| days | pages | rows | wall | pages/h | 429 | empty frame | short page | retries |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 30/30 | 39 | 6,016 | 84 s | **1,672** | 0 | 0 | 0 | 0 |

- Page time: median 5.4 s, maximum 7.1 s.
- Weekdays: 223 deeds and 1.33 pages per day on average. All 3 weekend days were empty.
- Pilot 1, for comparison: 4 workers drew 1 HTTP 429 and 3 pages with no frame (each ~31–33 s,
  all after a burst). The same pages succeeded at 1 worker. Logs are in `docs/pilot1/`.

## Projection

- 9,827 days: 7,019 weekdays and 2,808 weekend days.
- 1.54M deeds ÷ 7,019 weekdays ≈ 219 per weekday, which matches the sample (223).
- Pages ≈ 7,019 × 1.33 + 2,808 ≈ **12,200**.
- ETA ≈ **7.3 h at 3 workers** (1,672 pages/h). If the Clerk keeps throttling and the runner
  settles at 1 worker, ≈ 22 h. Check the live figure in `progress.json`.

## After the run

1. `ls ~/bexar-data/clerk/failed/` should be empty. If not, re-run the command.
2. Check that rows add up: the sum of `numRecords` over `days/*.json` should match the
   ~1.54M estimate.
3. Linking: once the BCAD capture finishes, build `deed_num → prop_id` and
   `(volume, page) → prop_id` from BCAD deed histories. Join these pages to that table,
   then build prepared inputs with `tools/build_inputs.py` (`CLERK_CAPTURE=` points at a
   capture dir) and transform with Elephant CLI 2 build 94db3af.

## First 10 minutes of the full run (PID 20701)

- **Minutes 1–3, 3 workers:** 2 × HTTP 429 (on 2026-11-01 and 2026-10-01, each the first
  page after about 2 minutes of steady requests) and 3 pages with no frame right after
  them. All 5 pages succeeded on retry.
- **Response:** the runner dropped to 2 workers. From 10:45 to 10:52 UTC there were 0
  failures.
- **At 10:52 UTC:** 163 of 9,827 days done, 189 pages, 0 failed days. The rate was 900
  pages/h (648 days/h), averaged over the run including the backoff pauses. ETA 14.9 h.
- **Rate limit:** sustained 3 workers on this egress hits the Clerk's limit within minutes;
  2 workers holds. The runner tries 3 again after 150 clean pages, then falls back. Expect
  roughly 10–15 h in total, not the 7.3 h measured over the 30-day burst.

## Extra-exit trial (2026-11-26, approved by Utku)

**Question:** is the Clerk's throttling per address, and would Mullvad SOCKS5 exits add
throughput?

**Exits checked** (am.i.mullvad.net, DNS through the proxy). BCAD already uses
us-mkc-wg-socks5-001, us-chi-wg-socks5-101 and us-txc-wg-socks5-001; the Tax Office
runs direct only, so none of those were used here.

| exit | relay | address | provider |
| --- | --- | --- | --- |
| direct | us-hou-wg-001 (tunnel) | 37.19.221.134 Houston | DataPacket |
| dal (test) | us-dal-wg-socks5-001 | 146.70.211.67 Dallas | M247 |
| atl (test) | us-atl-wg-socks5-001 | 45.134.140.131 Atlanta | DataPacket |
| den (spare) | us-den-wg-socks5-101 | 37.19.210.2 Denver | DataPacket |
| bos (spare) | us-bos-wg-socks5-101 | 149.40.50.99 Boston | DataPacket |
| extra probe | us-dal-wg-socks5-701 | 23.234.104.35 Dallas | Tzulo |

**Baseline (direct only, 3 workers, events.log):**

| window | pages | pages/h | 429 | empty pages |
| --- | --- | --- | --- | --- |
| 15 min | — | 1,156 | 0 | 3 |
| 30 min | — | 1,098 | 1 | 9 |
| 60 min | 1,074 | 1,074 | 1 | 18 |

**Result through the SOCKS5 exits:** 0 pages on all 5 exits, so the 15-minute trial
could not produce a throughput comparison.

- Chromium with `--proxy-server socks5://…`, using the approved profile, clears the first
  managed challenge (403 → `/cdn-cgi/challenge-platform` → `/results` 200) and loads the
  app.
- Cloudflare then runs a second, in-app challenge (`challenges.cloudflare.com
  …/challenge-platform/h/g/fo/…` XHRs end `ERR_ABORTED`). The app never opens
  `wss://bexar.tx.publicsearch.us/ws`, so no `FETCH_DOCUMENTS_FULFILLED` frame arrives.
- On the direct tunnel the same page opens the websocket and returns the frame.
- No visible Turnstile or interactive widget appeared.
- Passing that second challenge would need more than the approved profile (for example
  loading stylesheets or scripts the profile blocks, or fingerprint changes), so I did not
  try.
- In the 2-exit trial run, both test exits returned 403 with no frame on their first page.
  The rule "more than one exit refused within 10 min" switched the run to direct only.
  The 3-in-10-min drop rule fired on its own in the single-exit test.

**Decision:** direct only, as before. The 20% gain could not be met, because the extra
exits gave 0 pages/h. Whether the throttling is per address remains unproven: these
exits are refused by Cloudflare's bot scoring, not by the Clerk's rate limit.

**Runner changes** (`tools/capture-days.mjs`, `tools/profile.mjs`):
- `--exits` / `--spares`: one browser per worker through each exit, at most 2 workers per
  proxy exit and 3 direct. Each exit has its own backoff and refusal counts.
- Drop rules: a proxy exit with 3 refusals in 10 min is dropped; more than one proxy exit
  refused within 10 min means direct only. A proxy connection error takes that exit out
  for 5 min and is not counted as a refusal.
- Each receipt and `events.log` line records the exit (name, relay, address).
- `progress.json` has an `exits` block with per-exit pages, 429/403/empty counts,
  refusals in the last 10 min, proxy errors and a 15-min rate.
- `switches.log` records exit checks, drops, failover and failback.
- 403 is no longer treated as final before the challenge has had time to clear.

**Failover:**
- Trigger: direct gets no ready page for more than 10 min while it keeps being refused.
- The runner checks each spare (den, then bos) with am.i.mullvad.net, then requires one
  ready Clerk page through it before moving the whole run (2 workers).
- In failover it probes direct every 30 min and moves back when a page succeeds.
- Today every Mullvad SOCKS5 exit fails that probe. A failover would log
  `failover-unavailable` and stay on direct with backoff; this is not an available
  remedy. Remaining options if direct is blocked: switch the WireGuard tunnel relay
  itself (a different direct address, which needs the operator because the other tracks
  share the tunnel), or a records request to the Clerk.
- The failover path itself has not been exercised live.

**Restart:**
- PID 63989 was stopped with SIGTERM at 2,126 days done (2,818 pages, 2 × 429 and 31
  empty pages since its start). It had been started by another session's command, not as
  PID 20701.
- Restarted as **PID 28601**:

```bash
PLAYWRIGHT_NODE_MODULES=<playwright node_modules> nohup node capture-days.mjs --out ~/bexar-data/clerk \
  --from 2000-01-01 --to 2026-11-26 --order desc --label full --exits direct:3 \
  --spares den=us-den-wg-socks5-101,bos=us-bos-wg-socks5-101 --spare-workers 2 \
  >> ~/bexar-data/clerk/capture-full.out 2>&1 < /dev/null & disown
```

- First 2 minutes after the restart: 42 pages, 1,249 pages/h, 0 refusals. ETA 11.7 h:
  7,670 days remaining at about 650 days/h.

## Slowdown diagnosis and controller fix (2026-11-26 16:05 UTC)

**Symptom:** PID 28601 cut its workers 3 → 2 at 15:40 and 2 → 1 at 15:52 UTC. The rate fell
from about 1,000 to 344–412 pages/h, and the ETA rose to 13–14 h.

**Findings from `events.log`:**

- The 403s are short Cloudflare managed-challenge waves on our IP.
  - Every failed 403 waited the full ~32 s and got no data frame. Successful pages on
    direct never start with a 403.
  - 28 of 29 failed pages succeeded on the very next attempt (median 40 s later), and the
    last one on the third.
  - They arrive in clusters: refusals 0–0.2 min apart across workers.
  - The rate is flat at 4–8 per 30 min (1–2%) from 13:30 to 16:00, not escalating.
- It is not a session problem. Each page uses a fresh browser context, so there is no
  cookie or session to expire.
- It is not load-driven: refusals were 1.76% at 3 workers, 0.72% at 2, and 1.96% at 1
  (51 pages).
- Page time rose 10–17% within each size bucket while the run moved from 2020 into 2016,
  for example 9.2 → 10.5 s for 150–250-row pages. This is server-side and unrelated to the
  403s.
- **Cause of the slowdown:** the old rule cut a worker on 3 refusals among the last 20
  pages, and one wave hits all 3 workers at once. The rule cut capacity without reducing
  refusals, then needed 150 clean pages to add a worker back.

**SOCKS route (us-den-wg-socks5-101, not in exits-in-use.txt):**

- Tested with nothing blocked (stylesheets, images and fonts allowed): it still fails.
  The first challenge clears, the second, in-app Cloudflare challenge
  (`challenges.cloudflare.com …/fo/`, `…/eb/`) aborts, and no websocket and no data follow.
- So the blocked resources are not the cause. DNS is not the cause either: the page and
  the first challenge load through the proxy.
- What remains is the reputation of the shared Mullvad exit addresses.
- No fix exists within the approved profile, so there was no switch.

**Change (`tools/capture-days.mjs`):**

- Refusals within 90 s of each other on one exit count as one episode, and backoff
  advances once per episode.
- A worker is dropped only for 5 episodes in 10 min (the most seen in any 10-min window
  was 4), or when the same page is refused again on retry (1 in ~5,000 pages).
- A worker is added back after 60 clean pages with no refusal in the last 10 min.
- `progress.json` now includes `refusal_episodes_10min` per exit.

**Restart:**

- PID 28601 was stopped with SIGTERM at 3,814 days done (4,972 pages, 0 failed days).
- Restarted as **PID 75486** with the same command.

**Result after the restart:**

- First 12.8 min: 171/175 pages ready, **~800 pages/h**, still on 3 workers.
- 4 refusals (2 × 403, 2 empty), all cleared on retry. Median page time 9.5 s.
- ETA 10.8 h (about 03:05 UTC on 2026-11-27): 5,869 days left at 544 days/h.
