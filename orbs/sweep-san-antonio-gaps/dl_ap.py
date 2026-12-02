"""Download Bexar County address points (all fields + WGS84 point), 2 workers, with receipts."""
import json, hashlib, time, datetime, urllib.parse, urllib.request, os, concurrent.futures as cf
U = 'https://services7.arcgis.com/uFAr0LUPy14bDaLg/arcgis/rest/services/BexarCountyAPs041626/FeatureServer/0/query'
OUT = '/home/user/sa/raw/bexar_ap'; os.makedirs(OUT, exist_ok=True)
N, PAGE = 921772, 2000

def fetch(off):
    p = {'where': '1=1', 'outFields': 'FID,HOUSE_NUMB,StreetNumS,PreDir,Street_Nam,Street_Typ,PostDir,ZIPCode,Address,unit,addrtype',
         'outSR': '4326', 'orderByFields': 'FID', 'resultOffset': off, 'resultRecordCount': PAGE, 'f': 'json'}
    path = f'{OUT}/page_{off:07d}.json'
    if os.path.exists(path) and os.path.getsize(path) > 1000:
        return None
    q = U + '?' + urllib.parse.urlencode(p)
    for a in range(6):
        try:
            with urllib.request.urlopen(q, timeout=120) as r:
                b = r.read(); s = r.status
            if b'"features"' in b:
                break
        except Exception as e:
            s = str(e)
        time.sleep(2 ** a)
    open(path, 'wb').write(b)
    return {'url': q, 'utc': datetime.datetime.now(datetime.UTC).isoformat(), 'status': s, 'sha256': hashlib.sha256(b).hexdigest(), 'path': path}

with cf.ThreadPoolExecutor(2) as ex, open(f'{OUT}/receipts.jsonl', 'a') as rc:
    for r in ex.map(fetch, range(0, N, PAGE)):
        if r:
            rc.write(json.dumps(r) + '\n'); rc.flush()
print('done')
