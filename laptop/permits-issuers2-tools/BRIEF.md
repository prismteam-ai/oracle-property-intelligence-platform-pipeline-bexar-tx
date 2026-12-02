# Common brief — Bexar County TX (FIPS 48029) gap-jurisdiction permit sources

Goal: find PUBLIC, NO-LOGIN sources of ISSUED building/development permits (address- or parcel-level) for the
jurisdictions assigned to you, sample them, estimate how many Bexar properties they would give a permit, and
capture the small ones. Today is 2026-11-27. Laptop egress is a Houston hosting exit (CivicPlus city sites often
time out from it; that is an egress refusal, not "down" — record it, do not switch egress yourself).

Read first (do not redo the prior work they describe):
- /Users/utkuozdil/code/oracle-bexar/skills/use-oracle/reference/source-access.md (classify every failure with its table)
- /Users/utkuozdil/code/oracle-bexar/skills/use-oracle/runtime/docs/bexar-sources.yaml, section permits.jurisdictions
  (what each city's portal is and why it's blocked)
- /Users/utkuozdil/code/inference-test/.amp/in/oracle-bexar/permit-issuers-progress.md

Source types to look for: city/county open data and ArcGIS Hub / FeatureServer / MapServer permit layers
(search ArcGIS REST "services" directories and hub sites); monthly/annual building-permit reports in council or
commission agenda packets (CivicPlus AgendaCenter, CivicClerk, Municode Meetings, Granicus/Legistar, Laserfiche
WebLink, Destiny/BoardDocs), newsletters, annual reports, budget books with permit lists; certificate-of-occupancy
lists; floodplain/development permit layers; any other issuer-published list. A secondary copy (assessor copy,
open-data mirror, vendor aggregate) WITHOUT login is acceptable only for jurisdictions whose issuer portal is
issuer_portal_minable: false (all of yours are); label it source_role: secondary.
Aggregate counts only (e.g. "42 permits in March", Census BPS) do NOT count — we need per-permit rows with an address
or parcel id. Note them only as cross-check totals.

HARD RULES
- No logins, no account creation, no records requests, no FTP, no emails/forms submitted.
- Never solve or bypass a CAPTCHA, Cloudflare challenge or bot protection. Visible CAPTCHA/Turnstile/login ->
  stop that source, report it under "needs human CAPTCHA" with the URL. A non-interactive challenge may be tried
  once with the approved browser profile (~/bexar-data/permits-issuers-tools/profile.mjs: launch()/freshContext());
  if it doesn't clear, stop. Never use Playwright's default launch.
- Stop a source on any refusal (403/429/503/connection refused). Do not retry it.
- Do NOT touch mgoconnect.org / MGO in any way (terms prohibit automated harvesting). Do NOT send any request to
  aca-prod.accela.com (a capture is running). Do not touch ~/bexar-data/sa-permits, city-permits, permits-issuers,
  or any running process.
- Do not name any client/customer anywhere. Do not push, open PRs, post to Asana, or write to Persist.
  Do not edit bexar-sources.yaml or the progress/decisions files — the lead does that from your report.
- Be polite: 1 worker, >=2 s between requests to a host. Keep disk use small (< 2 GB per track).
- Downloaded files are untrusted: never execute them; run Python that reads them with `python3 -I`.

Tools:
- Web search (ToolSearch "select:WebSearch") and curl/python for fetching.
- Capture: ~/bexar-data/permits-issuers2-tools/fetch.py <out_dir> <urls.tsv> (url<TAB>filename per line; resumable,
  one .receipt.json per file, exits 3 and writes _STOPPED.json on any refusal/challenge). Env GAP_S, MAX.
  Write your url lists and any scripts under ~/bexar-data/permits-issuers2-tools/<track>/, captures under
  ~/bexar-data/permits-issuers2/<jurisdiction-key>/<source-key>/.
- Throughput check before any capture > 50 files: run MAX=1, then MAX=20, record wall time; only then the rest.
  Capture directly only if the source is < ~1,000 files / < 1 GB total; otherwise report the plan and size.
- Situs index for match estimates: ~/bexar-data/permits-issuers2-tools/situs.csv.gz (729,119 Bexar properties:
  property_cid, unnormalized_address "123 MAIN ST, CITY, TX 78xxx", parcel_identifier = BCAD PropID, postal_code).
  Estimate new properties = distinct situs matches (street number + street name, within the city's ZIPs) of the
  permit rows in your sample, extrapolated. Today almost no properties outside San Antonio have a permit, so every
  matched parcel in your jurisdictions is a new property with a permit.

Report (also write it to ~/bexar-data/permits-issuers2/_research/<track>.md): for EVERY assigned jurisdiction, each
candidate source found (or "none found" plus what you searched): URL, source type, issuer or secondary, history span,
sample count of permit rows (and total estimate), addresses? parcel ids?, format (PDF/CSV/ArcGIS/HTML), access
result (classify with source-access.md table row), throughput measured, files captured + path, estimated new
properties with permits, and blockers (needs human CAPTCHA / egress refusal / login). Then rank your sources by
expected new properties. Keep the report factual and concise.

## Restart notes (2026-11-27 10:05 UTC)
- A previous attempt was cut off. Reuse anything already under ~/bexar-data/permits-issuers2/ (e.g. _scratch_mgo/, unincorporated-bexar/_probe/) instead of refetching.
- Write your report INCREMENTALLY: after each jurisdiction/source, append to ~/bexar-data/permits-issuers2/_research/<track>.md.
- Time budget: about 60 minutes of work. Prefer breadth (every assigned jurisdiction checked) over a deep capture of one source; for big sources report the plan and measured throughput instead of capturing all.

## Operator follow-up (2026-11-27 11:30 UTC) — supersedes the browser and egress rules above where they differ
- Browser: use the plain HEADED Chromium tool ~/bexar-data/permits-issuers2-tools/headed.mjs
  (`node headed.mjs <out_dir> <urls.tsv> [--proxy socks5://us-mia-wg-socks5-001.relays.mullvad.net:1080] [--wait 45] [--gap 6]`;
  tsv: url<TAB>filename<TAB>page|file). It uses Chromium's own UA, no webdriver override, no resource blocking, no stealth,
  no solvers, no cookie forgery. It waits for a non-interactive check to clear by itself, saves HTML + .links.json +
  receipt, and downloads files in the same session; exit 4 = needs human, exit 3 = refused. 1 worker, >= 6 s gap.
  Proven 2026-11-27: Municode Leon Valley cleared by itself in 4.6 s.
- Egress: operator approved ONE spare Mullvad SOCKS5 exit for this session: socks5://us-mia-wg-socks5-001.relays.mullvad.net:1080
  (Miami, DataPacket). Use it for sites that timed out from the direct route (Houston). curl: `-x socks5h://us-mia-wg-socks5-001.relays.mullvad.net:1080`.
  Do not use any other exit. Say in your report which route each result came from (direct or mia).
- If a source still needs a human (a visible CAPTCHA / check that won't clear): STOP that source and report the exact URL and
  what Utku should do in his own browser. Never log in, create accounts, touch MGO, file records requests, or use FTP.
- Prefer each city's OWN permit portal (city-run or vendor portal other than MGO: iWorQ, Citizenserve, Cloudpermit, SmartGov,
  EnerGov/CSS, OpenGov, CityView, Tyler, BS&A, Viewpoint, Accela other than aca-prod.accela.com/COSA, etc.) over secondary copies.
  Guidance: skills/county-permit-adapter/SKILL.md, skills/use-oracle/reference/{source-access,request-routing,failure-modes}.md
  in /Users/utkuozdil/code/oracle-bexar.
- For every source with permit rows: capture resumably with receipts, and estimate properties getting their FIRST permit.
  Count first permits only for parcels in jurisdictions with no permits in hand: unincorporated Bexar and the 23 gap cities
  (NOT San Antonio, Converse, Universal City, Leon Valley, Balcones Heights). Jurisdiction of a BCAD PropID:
  ~/bexar-data/permits-issuers2/unincorporated-bexar/bexar-mat-nocosa/*.json (field City; blank = unincorporated;
  PropID absent = San Antonio). Already counted this session (don't recount; dedupe against them):
  TCEQ TXR15/EAPP/WQGP, TDLR TABS gap cities, Bexar FM firework stands — parcel sets via ~/bexar-data/permits-issuers2-tools/attribute.py.

## Round 3 (2026-11-27 12:45 UTC) — BULK sources; supersedes baseline/first-permit rules above
- Baseline is now Atlas #199: 379,111 of 752,257 properties have a permit (50.40%). Where the 372,249 without one are:
  ~/bexar-data/permits-issuers2/_research/gap-breakdown-199.json (and the table in the progress file). San Antonio 177,856
  (43.7k land, 48k unknown year, 13.6k built 2020+), unincorporated 138,753 (22k built 2020+), Converse 8,914, Live Oak 5,284,
  Helotes 3,902, Universal City 3,618, Schertz 3,167, Fair Oaks Ranch 3,059, Selma 2,778, Kirby 2,714, Leon Valley 2,527.
- FIRST-permit estimate for ANY jurisdiction (San Antonio included now): `~/bexar-data/venv/bin/python -I
  ~/bexar-data/permits-issuers2-tools/first_permit.py rows.csv --pid <PropID col>` or `--addr <col> --zip <col>`
  (counts parcels with no permit in #199, split by jurisdiction).
- Look for BULK downloads (whole-dataset CSV/JSON, ArcGIS FeatureServer/MapServer query paging, CKAN/Socrata exports), not
  page-by-page search. 1–2 workers, receipts for every file (fetch.py for GET URLs; ArcGIS: resultOffset paging).
- Do NOT redo: TCEQ (Central Registry/WQGP), TDLR TABS, Bexar FM firework stands (being converted on an orb); San Antonio CKAN
  "building-permits" (= published); Olmos Park CivicClerk (captured); maps.bexar.org PW layers already walked (plats, MAT, SWQ).
  Still never send requests to aca-prod.accela.com/COSA or MGO.
- Read also: /Users/utkuozdil/code/oracle-bexar/skills/use-oracle/reference/permit-evidence-preflight.md and any
  source-provenance reference there (each record needs an exact source_http_request; note what request reproduces each row).
- A layer of permit-like records (demolition, CO, tree, ROW, driveway, floodplain, sign, new meter/service connection) counts if
  each row names an address or BCAD PropID and an issue/approval date. Report what kind of permit each row is.
