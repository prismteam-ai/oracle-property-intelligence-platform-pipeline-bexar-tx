import duckdb, json
from shapely.geometry import shape, Point
from shapely.prepared import prep
lim = prep(shape(json.load(open('/home/user/bexar/t4/COSABoundary.geojson'))['features'][0]['geometry']))
c = duckdb.connect('/home/user/bexar/bx.duckdb')
rows = {}
for l in open('/home/user/bexar/t4/bxcomat.jsonl'):
    a = json.loads(l)
    if a['PropID'] in rows: continue
    try: lon, lat = float(a['Longitude']), float(a['Latitude'])
    except: lon = lat = None
    ins = lim.contains(Point(lon, lat)) if lon else None
    rows[a['PropID']] = (a['PropID'], lon, lat, ins, (a['City'] or '').strip())
c.execute("create or replace table t4geo(pid varchar, lon double, lat double, in_cosa boolean, bx_city varchar)")
c.executemany("insert into t4geo values (?,?,?,?,?)", list(rows.values()))
c.execute("""create or replace table t4j as select t.*, g.lon, g.lat, g.in_cosa, g.bx_city from t4 t left join t4geo g using(pid)""")
print(c.execute("""select band, count(*) n, count(lon) geo, count(*) filter(where in_cosa) inside,
  count(*) filter(where bx_city='CITY OF SAN ANTONIO') bx_cosa,
  count(*) filter(where in_cosa and bx_city='CITY OF SAN ANTONIO') both_
  from t4j group by 1 order by 1""").fetchall())
print(c.execute("""select zip, count(*) n, count(*) filter(where in_cosa) inside from t4j group by 1 order by 2 desc limit 12""").fetchall())
print(c.execute("""select bx_city, in_cosa, count(*) from t4j group by 1,2 order by 3 desc limit 12""").fetchall())
c.execute("copy (select pid,band,yb,zip,addr,lon,lat,in_cosa,bx_city,legal from t4j) to '/home/user/workspace/.amp/in/artifacts/t4/t4_parcels_cosa.csv.gz'")
