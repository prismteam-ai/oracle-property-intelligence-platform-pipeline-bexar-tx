# Bexar County, TX: Oracle mining scripts (Nov 26 – Dec 2, 2026)

This folder holds the code the Oracle agent and its helper threads wrote while mining Bexar County, TX for Opendoor
(Asana story "Mine Bexar, TX for Opendoor: county, sales, tax and permits"). It covers the County, Sales History,
Tax and Permits data groups. It is checked in as it ran: no captured data, receipts, outputs or credentials.

Results are published through elephant-xyz/atlas: County, Sales and Tax in #188, #190, #197 and #215; Permits in
#188, #196, #199, #202, #236 and #257, with one final permits PR still to come.

## Layout

| Folder | What it is |
| --- | --- |
| `oracle-runtime/` | Bexar county modules written into the team kit's Oracle runtime (`skills/use-oracle/runtime/counties/bexar/` plus `docs/bexar-sources.yaml`), one copy per worktree: `bcad`, `clerk`, `tax-office`, `sa-permits`, `city-permits`, `main`. `convert/` is the converter that turns captures into lexicon records and builds the county and permits archives. |
| `laptop/` | Collectors and tools that ran on the operator's laptop: MGO Connect harvest (`mgo/`, `mgo-detail/`), Kirby iWorQ (`kirby-iworq/`), city permit issuers (`permits-issuers*-tools/`), the San Antonio legal-description relink (`legal-relink/`), Leon Valley reports, Tax Office and BCAD helpers, and the coverage report source checks (`coverage-src/`). |
| `orbs/<name>/` | Code from each cloud orb thread, with that orb's `MANIFEST.md` (one line per file: what it does and which source it serves) and `THREAD.txt` (the Amp thread that wrote it). |

## Orb folders

| Folder | Thread work |
| --- | --- |
| `bcad-and-tax-office` | BCAD account capture and missing-ID probe, Tax Office benchmark, SA legacy link rules, legal-relink kit |
| `county-publish-clerk-smartgov` | County archive publish and readback, Clerk probe, Universal City SmartGov, Leon Valley, county stormwater |
| `sa-portal-and-suburbs` | San Antonio legacy portal tests, BuildSA, right-of-way, Balcones Heights and China Grove packets, suburb linker |
| `permits-pr-builder` | Permits PR builds #188–#257: SA linkers and sweeps, staged-source tracks, finalize, CAR and Filebase upload, supervisors, coverage analysis |
| `county-pr2-tax-sales-build` | County PR #2 / #197 / #215 builds: full-county merge, CAR unpack and merge, Clerk recount, tables, Filebase helpers |
| `oracle-county-sales-tax-agent` | Oracle agent closing County, Sales and Tax gaps: BCAD fetchers, TDHCA, Clerk legal join |
| `oracle-permits-agent` | Oracle agent for missing permit sources: Fair Oaks Ranch, septic (OSSF), BSB orders, Wayback scanners, month-gap checks |
| `sweep-san-antonio-gaps`, `sweep-suburbs`, `sweep-unincorporated` | Permit gap sweeps by area |
| `converse-smartgov`, `opengov-and-lytle`, `council-packets`, `unt-sa-monthly-reports`, `cosa-permits-issued-xy` | Single-source harvesters, parsers and linkers |
| `pre1998-and-city-limits-tests`, `harris-denton-ideas-probes` | Feasibility tests (read-only probes) |
| `clerk-deed-converter` | County Clerk deed track (converter, lib modules), county merge, state permit linkers and stagers |
| `legal-relink-shards` | Shard runners and watchdog for the San Antonio legal-description relink |

## Running them

- Credentials come from the environment (`FILEBASE_ACCESS_KEY`, `FILEBASE_SECRET_KEY`, GitHub token) or from
  `~/.config/bexar/*.env`; none are stored here.
- Many scripts still default to the paths of the machine they ran on (`/Users/utkuozdil/bexar-data/...`, orb
  workspace paths). Pass your own paths or edit the defaults.
- Collection rules followed throughout: one worker per site, measured pacing, receipts for every response, stop on a
  block or challenge, no paid data and no records requests.
- Some orb folders note superseded attempts (for example linkers that linked 0 rows); their `MANIFEST.md` says so.
