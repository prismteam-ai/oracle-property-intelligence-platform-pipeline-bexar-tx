"""Build the 0.203.0 per-jurisdiction permit coverage table. Usage: coverage_table.py <buildsa_estimate.json> <out.md> <out.yaml-fragment>"""
import json, sys, statistics
P = json.load(open('/Users/utkuozdil/bexar-data/permits-issuers/_coverage/city-parcels.json'))
est = json.load(open(sys.argv[1]))['counts'] if len(sys.argv) > 1 and sys.argv[1] != '-' else {}
par = lambda k: P.get(k) if isinstance(P.get(k), int) else None
UNINC = 214914
# key: (name, issuer portal, source role, history start in hand, issuer earliest, records in hand, years covered, parcels, minable-not-harvested)
cand = est.get('candidate_permits', 0)
rows = [
 ('san-antonio', 'San Antonio', 'Legacy Permit Data Portal (Hansen) + BuildSA Accela COSA; published set = City DSD open-data extract of BuildSA', 'primary', '1998-01-01 (legacy); 2020-11-30 (published extract)', '1980 (BuildSA converted subset); 1998 (legacy)', 1880506 + 451849, 28.9, par('San Antonio'), 'BuildSA (issuer current system): captured 2020-11-01..2022-08-21 (Building) / ..2022-06 (Fire, PublicWorks, LandDevelopment), 364,427 index records, 35,500 improvement permits not in the published set; stopped by HTTP 503 at Building 2022-08-22 — remaining 2022-08-22..2026-11 (~84k est.) and the pre-2020-11 converted subset (1980+) not captured'),
 ('unincorporated-bexar', 'Unincorporated Bexar County', 'OpenGov (no public search) + MGO JID 215 (login) + County SWQ ArcGIS', 'primary', '2012-04-18 (SWQ only)', 'unverified (OpenGov ~2024)', 3231, 14.6, UNINC, 'none minable'),
 ('converse', 'Converse', 'SmartGov', 'primary', '2021-08-27 (99% from 2025-01)', 'pre-SmartGov paper (offline)', 3762, 1.9, par('Converse'), 'none'),
 ('universal-city', 'Universal City', 'SmartGov', 'primary', '2021-09-28', 'pre-SmartGov (offline)', 5865, 5.2, par('Universal City'), 'none'),
 ('leon-valley', 'Leon Valley', 'City monthly MGO permit PDFs (MGO JID 216 login)', 'primary', '2021-11', 'pre-2021 (Municode folder challenged; offline)', 6647, 4.9, par('Leon Valley'), 'Municode MuniDocs folder (challenge did not clear)'),
 ('balcones-heights', 'Balcones Heights', 'Cloudpermit', 'primary', '2026-05-01', 'iWorQ era (offline)', 37, 0.55, par('Balcones Heights'), 'none'),
]
blocked = [('alamo-heights','Alamo Heights','MGO 415 login'),('cibolo','Cibolo','MGO 420 login'),('helotes','Helotes','MGO 159 login'),('hill-country-village','Hill Country Village','MGO 421 login'),('live-oak','Live Oak','MGO 418 login'),('olmos-park','Olmos Park','MGO 139 login'),('shavano-park','Shavano Park','MGO 246 login'),('terrell-hills','Terrell Hills','MGO 280 login'),('von-ormy','Von Ormy','MGO 567 login'),('windcrest','Windcrest','MGO 154 login'),('lytle','Lytle','CivicGov 4.0 login'),
 ('castle-hills','Castle Hills','paper; site forms only'),('fair-oaks-ranch','Fair Oaks Ranch','email; forms only'),('selma','Selma','no online system'),('schertz','Schertz','CityView, no permit records public'),('china-grove','China Grove','paper'),('elmendorf','Elmendorf','paper'),('grey-forest','Grey Forest','paper'),('hollywood-park','Hollywood Park','paper, in person'),('kirby','Kirby','intake forms'),('st-hedwig','St. Hedwig','paper'),('sandy-oaks','Sandy Oaks','HeyGov intake'),('somerset','Somerset','paper')]
rate = {r[0]: r[6] / r[8] * 1000 / r[7] for r in rows if r[8]}
peers = [rate[k] for k in ('san-antonio', 'converse', 'universal-city', 'leon-valley', 'balcones-heights')]
med = statistics.median(peers)
md = ['| jurisdiction | issuer | role | history start (in hand) | issuer earliest | records in hand | parcels | per 1,000 parcels (total) | per 1,000 parcels / year | flags | minable not yet harvested |', '|---|---|---|---|---|---:|---:|---:|---:|---|---|']
ym = ['  coverage_0203:', f'    computed_at: "2026-11-27"', f'    parcels_basis: "County GIS Parcels (PropID>0) intersecting LocalJurisdictions city polygons; unincorporated = 729,119 - cities - JBSA (approx.)"', f'    peer_median_per_1000_parcels_per_year: {med:.0f}', '    rows:']
for k, n, iss, role, hs, ie, rec, yrs, pc, mnh in rows:
    per = rec / pc * 1000; py = rate[k]; fl = []
    if py < 0.5 * med: fl.append(f'>50% below peer median ({py:.0f} vs {med:.0f}/yr)')
    if k != 'unincorporated-bexar' and ie and not ie.startswith('1998'): fl.append('history starts after issuer earliest record')
    if k == 'san-antonio': fl.append('published extract starts 2020-11-30, issuer holds 1980+ (legacy 1998+ in #188; BuildSA pre-2020 queued)')
    if k == 'unincorporated-bexar': fl.append('only storm-water permits; OpenGov not public')
    md.append(f'| {n} | {iss} | {role} | {hs} | {ie} | {rec:,} | {pc:,} | {per:,.0f} | {py:,.0f} | {"; ".join(fl) or "none"} | {mnh} |')
    ym += [f'      - key: {k}', f'        source_role: {role}', f'        history_start_in_hand: "{hs}"', f'        issuer_earliest_record: "{ie}"', f'        records_in_hand: {rec}', f'        parcels: {pc}', f'        permits_per_1000_parcels: {per:.0f}', f'        permits_per_1000_parcels_per_year: {py:.0f}', f'        flags: {json.dumps(fl)}', f'        minable_not_harvested: "{mnh}"']
for k, n, why in blocked:
    pc = par(n) or 0
    md.append(f'| {n} | {why} | primary | none | unverified | 0 | {pc:,} | 0 | 0 | no issuer records in hand (100% below peer median) | none minable |')
    ym += [f'      - key: {k}', '        source_role: primary', '        records_in_hand: 0', f'        parcels: {pc}', f'        flags: ["no records in hand: {why}"]', '        minable_not_harvested: "none"']
open(sys.argv[2], 'w').write('\n'.join(md) + f'\n\nPeer median (San Antonio, Converse, Universal City, Leon Valley, Balcones Heights): {med:.0f} permits per 1,000 parcels per year.\n')
open(sys.argv[3], 'w').write('\n'.join(ym) + '\n')
print('\n'.join(md)); print('median', med)
