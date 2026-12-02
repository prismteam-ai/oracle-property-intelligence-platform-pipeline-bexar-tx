import duckdb, requests, json, time, os
c = duckdb.connect('/home/user/bexar/bx.duckdb')
c.execute("""create or replace table t4 as select pid,yb,zip,addr,legal,subdiv,
  case when yb<=2020 then '98-20' else '21+' end band
  from props where city='SAN ANTONIO' and not(in202 or inp5) and property_type='SingleFamily' and yb>=1998""")
ids = [r[0] for r in c.execute("select pid from t4 order by pid").fetchall()]
print(len(ids), flush=True)
out = '/home/user/bexar/t4/bxcomat.jsonl'
done = set()
if os.path.exists(out):
    for l in open(out): done.add(json.loads(l)['PropID'])
todo = [i for i in ids if i not in done]
U = 'https://maps.bexar.org/arcgis/rest/services/PW/BxCoOpenGov/MapServer/0/query'
with open(out, 'a') as f:
    for k in range(0, len(todo), 400):
        b = todo[k:k+400]
        w = "PropID in (" + ",".join("'%s'" % x for x in b) + ")"
        for t in range(4):
            try:
                r = requests.post(U, data={'where': w, 'outFields': 'PropID,Longitude,Latitude,City,ZIPCode,Yr_blt,Legal_desc',
                                           'returnGeometry': 'false', 'f': 'json'}, timeout=90).json()
                feats = r['features']; break
            except Exception as e:
                print('retry', k, e, flush=True); time.sleep(5)
        for ft in feats: f.write(json.dumps(ft['attributes']) + '\n')
        if k % 8000 == 0: print(k, len(feats), flush=True)
        time.sleep(1)
print('DONE', flush=True)
