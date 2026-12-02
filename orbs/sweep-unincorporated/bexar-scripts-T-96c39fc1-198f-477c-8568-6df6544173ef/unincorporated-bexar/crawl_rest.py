#!/usr/bin/env python3
"""Crawl an ArcGIS REST root: every folder, service, layer and table, with field names.
Writes JSONL (one line per layer/table) to argv[2]. Max 2 concurrent workers."""
import json, sys, urllib.request, concurrent.futures as cf

ROOT = sys.argv[1].rstrip('/')
OUT = sys.argv[2]

def get(url):
    sep = '&' if '?' in url else '?'
    req = urllib.request.Request(url + sep + 'f=json', headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except Exception as e:
        return {'_error': str(e)}

services = []
def walk(folder):
    d = get(ROOT + ('/' + folder if folder else ''))
    for s in d.get('services', []):
        services.append((s['name'], s['type']))
    for f in d.get('folders', []):
        walk(f)
walk('')
print(len(services), 'services', file=sys.stderr)

def svc(st):
    name, typ = st
    base = f'{ROOT}/{name}/{typ}'
    rows = []
    d = get(base + '/layers')
    if '_error' in d or 'error' in d:
        rows.append({'service': base, 'error': d.get('_error') or d.get('error')})
        return rows
    for kind in ('layers', 'tables'):
        for l in d.get(kind, []) or []:
            rows.append({'service': base, 'kind': kind, 'id': l.get('id'), 'name': l.get('name'),
                         'type': l.get('type'),
                         'fields': [f['name'] for f in (l.get('fields') or [])]})
    return rows

with open(OUT, 'w') as o, cf.ThreadPoolExecutor(2) as ex:
    for rows in ex.map(svc, services):
        for r in rows:
            o.write(json.dumps(r) + '\n')
