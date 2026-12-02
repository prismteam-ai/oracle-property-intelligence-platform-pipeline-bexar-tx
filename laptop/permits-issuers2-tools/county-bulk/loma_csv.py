import json,csv,sys,re,datetime
NOT={'COMAL COUNTY*','ATASCOSA COUNTY *','NEW BRAUNFELS, CITY OF','CIBOLO, CITY OF','WILSON COUNTY *','GUADALUPE COUNTY *','FLORESVILLE, CITY OF','GARDEN RIDGE, CITY OF','KENDALL COUNTY *','BULVERDE, CITY OF','LYTLE, CITY OF','NEW BERLIN, CITY OF','MEDINA COUNTY *','HIDALGO COUNTY *','LA VERNIA, CITY OF','LA COSTE, CITY OF'}
d=json.load(open(sys.argv[1]));w=csv.writer(open(sys.argv[2],'w',newline=''))
w.writerow(['case','category','outcome','date','community','address','lat','lon','project'])
n=0
for x in d['features']:
    a=x['attributes']
    if a['COMMUNITYNAME'] in NOT: continue
    p=a['PROJECTNAME'] or ''; parts=re.split(r';|--| - |,',p); addr=next((s.strip() for s in reversed(parts) if re.match(r'^\s*\d{2,6}\s+[A-Za-z]',s)),'')
    if not re.match(r'^\d+\s',addr):
        m=re.search(r'\b(\d{2,6}\s+[A-Z0-9 .]+?(?:ST|RD|DR|LN|AVE|BLVD|TRL|PKWY|CIR|CT|WAY|HWY|LOOP|PL|PASS|RUN|PATH|COVE|CV|TRAIL|ROAD|DRIVE|LANE|STREET)\b)',p.upper())
        addr=m.group(1) if m else ''
    dt=datetime.datetime.utcfromtimestamp(a['DATEENDED']/1000).date().isoformat() if a['DATEENDED'] else ''
    w.writerow([a['CASENUMBER'],a['PROJECTCATEGORY'],a['OUTCOME'],dt,a['COMMUNITYNAME'],addr,a['LAT'],a['LON'],p]);n+=1
print(n)
