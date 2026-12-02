"""TWDB water wells -> BCAD parcels (#197 geometry) for permits part 4.
Water wells only (no soil borings, monitor wells, plugging). A well links when its
lat/long lies inside exactly one parcel polygon and at least EDGE_M metres from that
parcel's edge; points outside every parcel (roads, ROW) or near an edge are dropped.
Driller/company/license are kept as unverified source text, never as a contractor."""
import json, math, os, sys, collections
import duckdb
from shapely import STRtree, Polygon, Point, points
from shapely.affinity import affine_transform

EDGE_M = 5.0
D = '/home/user/bexar-data/converted/_work/publish/county/pr2b/tables-merged'
L = '/home/user/levers'
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
EXCL = {'Environmental Soil Boring', 'Monitor'}

c = duckdb.connect()
p199 = set(r[0] for r in c.sql(f"select parcel_identifier from '{L}/p199/parcel.parquet'").fetchall())
ids, pcids, polys = [], [], []
for rid, pcid, pj in c.sql(f"select request_identifier, property_cid, polygon from '{D}/geometry/*.parquet' where polygon is not null").fetchall():
    pts = [(p['longitude'], p['latitude']) for p in json.loads(pj)]
    if len(pts) < 3:
        continue
    g = Polygon(pts)
    ids.append(rid); pcids.append(pcid); polys.append(g if g.is_valid else g.buffer(0))
tree = STRtree(polys)


def metres(geom, lat0):
    # local equirectangular projection, accurate to well under 1% over a parcel
    kx = 111320.0 * math.cos(math.radians(lat0)); ky = 110574.0
    return affine_transform(geom, [kx, 0, 0, ky, 0, 0])


wells = [r for r in json.load(open(f'{L}/twdb/bexar-wells.json', encoding='utf-8'))
         if r['ProposedUse'].strip() not in EXCL]
stats = collections.Counter()
links, props = [], {}
for r in wells:
    try:
        x, y = -abs(float(r['CoordDDLong'])), float(r['CoordDDLat'])
    except (TypeError, ValueError):
        stats['no_coordinates'] += 1; continue
    pt = Point(x, y)
    hits = [int(i) for i in tree.query(pt, predicate='within')]
    if not hits:
        stats['outside_all_parcels'] += 1; continue
    if len(hits) > 1:
        stats['inside_overlapping_parcels'] += 1; continue
    i = hits[0]
    edge = metres(polys[i].exterior, y).distance(metres(pt, y))
    for ring in polys[i].interiors if polys[i].geom_type == 'Polygon' else []:
        edge = min(edge, metres(ring, y).distance(metres(pt, y)))
    if edge < EDGE_M:
        stats['within_5m_of_edge'] += 1; continue
    stats['linked'] += 1
    rec = dict(r)
    driller = {k: rec.pop(k) for k in ['CompanyName', 'DrillerName', 'DrillerSigned', 'LicenseNumber',
                                       'ApprenticeSigned', 'ApprenticeRegistrationNumber', 'DrillerAddress1',
                                       'DrillerAddress2', 'DrillerCity', 'DrillerState', 'DrillerZip',
                                       'DrillerOtherCountry', 'DrillerCountry'] if k in rec}
    links.append({
        'well_report_tracking_number': r['WellReportTrackingNumber'],
        'parcel_identifier': ids[i], 'property_cid': pcids[i],
        'in_199': ids[i] in p199, 'edge_distance_m': round(edge, 2),
        'latitude': y, 'longitude': x,
        'proposed_use': r['ProposedUse'].strip(), 'type_of_work': r['TypeOfWork'].strip(),
        'drilling_start_date': r['DrillingStartDate'], 'drilling_end_date': r['DrillingEndDate'],
        'record': rec,
        'driller_unverified': driller,
    })
    props[ids[i]] = pcids[i]

with open(f'{OUT}/twdb-water-wells-links.jsonl', 'w') as f:
    for l in links:
        f.write(json.dumps(l, ensure_ascii=False) + '\n')
with open(f'{OUT}/property-ids.csv', 'w') as f:
    f.write('parcel_identifier,property_cid,in_199\n')
    for pid in sorted(props):
        f.write(f'{pid},{props[pid]},{str(pid in p199).lower()}\n')
summary = dict(
    source='TWDB Submitted Driller Reports (SDRDownload.zip), https://www.twdb.texas.gov/groundwater/data/data-well-reports.asp',
    oracle_class='WellPermit (secondary state source)',
    parcels='BCAD parcel polygons from County PR #3 (#197) tables root baguqeerappfksz5tjhlfbky3fns5qbikmzqyk4ss2w7huww2t7ohivwcefka',
    filter='Bexar; ProposedUse not in Environmental Soil Boring, Monitor; plugging reports excluded',
    link_rule=f'lat/long inside exactly one parcel and >= {EDGE_M} m from its edge',
    water_wells=len(wells), **stats,
    properties=len(props), properties_not_in_199=sum(1 for p in props if p not in p199),
    by_use=collections.Counter(l['proposed_use'] for l in links),
    contractor_note='driller_unverified holds TWDB driller/company/license text as submitted. Do not map it as a contractor without an official TDLR license lookup.',
)
json.dump(summary, open(f'{OUT}/SUMMARY.json', 'w'), indent=1)
print(json.dumps(summary, indent=1))
