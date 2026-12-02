# Split sample20.csv situs addresses into portal search fields (pid, street#, predir, street name, yb, addr).
# Empty predir is written as '-' because bash `read` collapses empty tab fields. Output: orb-backup/t3b_list2.tsv
import csv
SUF={'ST','AVE','DR','RD','CIR','BLVD','LN','CT','PT','WAY','PL','TRL','PKWY','LOOP','VIS','FLD'}
out=open('/home/user/workspace/.amp/in/orb-backup/t3b_list2.tsv','w')
for r in csv.DictReader(open('/home/user/workspace/.amp/in/artifacts/t3b/sample20.csv')):
    a=r['addr'].split(',')[0].split()
    sn=a[0]; rest=a[1:]; pd=''
    if rest[0] in ('N','S','E','W') and len(rest)>1: pd=rest[0]; rest=rest[1:]
    if len(rest)>1 and rest[-1] in SUF: rest=rest[:-1]
    st=' '.join(rest)
    if st=='RIVER VIS W': st='RIVER'  # manual fix used in the run
    out.write('\t'.join([r['pid'],sn,pd or '-',st,r['yb'],r['addr']])+'\n')
