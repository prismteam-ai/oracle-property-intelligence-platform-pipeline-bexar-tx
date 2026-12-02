"""Derive a PII-free CSV from MHWeb ownership zips (no owner/seller/lien names, addresses of people, phones)."""
import csv,glob,io,zipfile,sys,re,os
d=sys.argv[1]; out=os.path.join(d,'mh-ownership-bexar.csv')
KEEP=['CertNum','NewUsed','CertDate','Issue_Date','SO_Number','SO_Iss_Date','SaleDate','Cert_Status','Election_Type','Deed_Status','RightOfSur',
      'Label1','Serial1','Label2','Serial2','Label3','Serial3','ManufName','ManufDate','Model','Sections','SqrFeet','WindZone','InstallCounty','PrevCounty',
      'Loc_Addr1','Loc_Addr2','Loc_City','Loc_State','Loc_Zipcode']
w=csv.DictWriter(open(out,'w',newline=''),fieldnames=KEEP+['addr_clean','zip5','window','source_zip']);w.writeheader();n=0;seen=set()
for z in sorted(glob.glob(os.path.join(d,'mh-ownership-*.zip'))):
    win=re.search(r'(\d{4}H\d)',z).group(1)
    for nm in zipfile.ZipFile(z).namelist():
        for r in csv.DictReader(io.TextIOWrapper(zipfile.ZipFile(z).open(nm),encoding='latin-1')):
            k=(r.get('CertNum'),r.get('Issue_Date'),r.get('SO_Number'))
            if k in seen: continue
            seen.add(k); o={c:r.get(c,'') for c in KEEP}
            a=(o['Loc_Addr1'] or '').upper().replace(',',' ').replace('.',' ')
            a=re.sub(r'\s*(#|\bLOT\b|\bSPACE\b|\bSPC\b|\bUNIT\b|\bTRLR\b|\bTRAILER\b|\bAPT\b).*$','',a)
            o['addr_clean']=re.sub(r'\s+',' ',a).strip(); o['zip5']=(o['Loc_Zipcode'] or '')[:5]; o['window']=win; o['source_zip']=os.path.basename(z)
            w.writerow(o); n+=1
print(n,out)
