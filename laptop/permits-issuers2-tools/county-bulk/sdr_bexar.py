import csv,sys,collections
csv.field_size_limit(10**8)
src,out=sys.argv[1],sys.argv[2]
r=csv.reader(open(src,encoding='latin-1',newline=''),delimiter='|',quoting=csv.QUOTE_NONE)
h=next(r);i={k:j for j,k in enumerate(h)}
keep=['WellReportTrackingNumber','DateSubmitted','DrillingStartDate','DrillingEndDate','TypeOfWork','ProposedUse','OwnerName','OwnerAddress1','OwnerCity','OwnerZip','WellAddress1','WellAddress2','WellCity','WellZip','CoordDDLat','CoordDDLong','CompanyName','DrillerName','LicenseNumber','County']
w=csv.writer(open(out,'w',newline=''));w.writerow(keep);n=0
for row in r:
    if len(row)<len(h): continue
    if row[i['County']].strip().lower()!='bexar': continue
    w.writerow([row[i[k]] for k in keep]);n+=1
print(n)
