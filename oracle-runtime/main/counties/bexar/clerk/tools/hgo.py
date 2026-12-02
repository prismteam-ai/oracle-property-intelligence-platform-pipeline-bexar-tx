"""BCAD HGO helpers: fuzzy search -> candidate prop_ids, deed-history fetch. Plain HTTPS, sequential."""
import base64, io, json, re, sys, time, urllib.parse, urllib.request, zipfile, xml.etree.ElementTree as ET
B = 'https://hgo.harrisgovern.com/bexar/api/property'
def get(url):
    t = time.time()
    with urllib.request.urlopen(urllib.request.Request(url, headers={'Accept': 'application/json'}), timeout=40) as r:
        return r.status, r.read(), time.time() - t
def xlsx_rows(b):
    z = zipfile.ZipFile(io.BytesIO(b)); ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    ss = []
    if 'xl/sharedStrings.xml' in z.namelist():
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si', ns):
            ss.append(''.join(t.text or '' for t in si.iter('{%s}t' % ns['m'])))
    sh = ET.fromstring(z.read('xl/worksheets/sheet1.xml')); out = []
    for row in sh.iter('{%s}row' % ns['m']):
        vals = []
        for c in row.findall('m:c', ns):
            v = c.find('m:v', ns); isv = c.find('m:is', ns)
            if c.get('t') == 's' and v is not None: vals.append(ss[int(v.text)])
            elif isv is not None: vals.append(''.join(t.text or '' for t in isv.iter('{%s}t' % ns['m'])))
            else: vals.append(v.text if v is not None else '')
        out.append(vals)
    hdr = out[0]; return [dict(zip(hdr, r)) for r in out[1:]]
def search(text, year=2026):
    url = f"{B}/property-search/search-zip?searchText={urllib.parse.quote(text)}&taxYear={year}"
    st, b, dt = get(url)
    outer = zipfile.ZipFile(io.BytesIO(base64.b64decode(json.loads(b))))
    return url, xlsx_rows(outer.read([n for n in outer.namelist() if n.endswith('.xlsx')][0]))
def deed_history(pid):
    url = f"{B}/property-details/property-deed-history?propertyId={pid}"
    st, b, dt = get(url); return url, st, b
