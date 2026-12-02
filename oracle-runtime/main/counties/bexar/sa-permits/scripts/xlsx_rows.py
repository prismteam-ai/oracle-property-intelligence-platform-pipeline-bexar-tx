# Minimal stdlib XLSX reader: prints rows as JSON lines (first sheet).
import sys, zipfile, json, re, xml.etree.ElementTree as ET
NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
def col(ref):
    n=0
    for ch in re.match(r'[A-Z]+',ref).group(0): n=n*26+ord(ch)-64
    return n-1
def rows(path):
    z=zipfile.ZipFile(path)
    ss=[]
    if 'xl/sharedStrings.xml' in z.namelist():
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si',NS):
            ss.append(''.join(t.text or '' for t in si.iter('{%s}t'%NS['m'])))
    names=[n for n in z.namelist() if n.startswith('xl/worksheets/sheet')]
    sh=ET.fromstring(z.read(sorted(names)[0]))
    for r in sh.iter('{%s}row'%NS['m']):
        out={}
        for c in r.findall('m:c',NS):
            t=c.get('t'); v=c.find('m:v',NS); is_=c.find('m:is',NS)
            if t=='s' and v is not None: val=ss[int(v.text)]
            elif t=='inlineStr' and is_ is not None: val=''.join(x.text or '' for x in is_.iter('{%s}t'%NS['m']))
            else: val=v.text if v is not None else None
            out[col(c.get('r'))]=val
        m=max(out) if out else -1
        yield [out.get(i) for i in range(m+1)]
if __name__=='__main__':
    for r in rows(sys.argv[1]): print(json.dumps(r))
