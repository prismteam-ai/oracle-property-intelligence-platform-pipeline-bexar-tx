import json, sys, urllib.request, urllib.parse, collections
B='https://maps.bexar.org/arcgis/rest/services'
def q(url, data):
    req=urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), headers={'User-Agent':'Mozilla/5.0'})
    return json.load(urllib.request.urlopen(req, timeout=300))
c=q(B+'/LocalJurisdictions/MapServer/0/query', {'where':'1=1','outFields':'JURIS,TYPE','returnGeometry':'true','maxAllowableOffset':'20','f':'json'})
out={}
groups=collections.defaultdict(list)
for f in c['features']:
    groups[f['attributes']['JURIS'].strip()].append(f['geometry'])
for name, geoms in sorted(groups.items()):
    rings=[r for g in geoms for r in g['rings']]
    geom={'rings':rings,'spatialReference':c['spatialReference']}
    r=q(B+'/Parcels/MapServer/0/query', {'where':'PropID>0','geometry':json.dumps(geom),'geometryType':'esriGeometryPolygon','spatialRel':'esriSpatialRelContains' if False else 'esriSpatialRelIntersects','inSR':json.dumps(c['spatialReference']),'returnCountOnly':'true','f':'json'})
    out[name]=r.get('count', r)
    print(name, out[name], flush=True)
json.dump(out, open(sys.argv[1],'w'), indent=1)
