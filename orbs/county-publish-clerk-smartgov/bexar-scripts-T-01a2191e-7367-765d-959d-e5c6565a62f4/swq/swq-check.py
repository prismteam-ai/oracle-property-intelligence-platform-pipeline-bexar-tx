# Auto-check SWQ links: house number+street vs situs, lot/block vs legal. Usage: swq-check.py out/swq-links.csv
import csv,re,sys,random,collections
R=list(csv.DictReader(open(sys.argv[1])))
def chk(r):
  n=r['project_name'];s=r['situs'].upper();lg=r['legal'].upper()
  m=re.match(r'\s*(\d{2,6})\s+([A-Za-z]+)',n)
  if m:
    hn,st=m.group(1),m.group(2).upper()[:5]
    sm=re.match(r'(\d+)\s+(.*)',s)
    if sm and sm.group(1)==hn and st in sm.group(2): return 'match_addr'
    if sm and st in sm.group(2): return 'same_street_other_no(%s)'%sm.group(1)
    if not sm and st[:4] in s: return 'street_no_number'
    lm=re.search(r'\blot\s*[-_#]?\s*0*([A-Za-z]?\d+)',n,re.I)
    L=re.search(r'\bLOT\s+0*([A-Z]?\d+)',lg)
    if lm and L and L.group(1)==lm.group(1).upper(): return 'match_lot'
    return 'addr_mismatch'
  lm=re.search(r'\blot\s*[-_#]?\s*0*([A-Za-z]?\d+)',n,re.I); bm=re.search(r'\b(?:blk|block)\s*[-_]?\s*0*(\d+)',n,re.I)
  if lm:
    L=re.search(r'\bLOT\s+0*([A-Z]?\d+)',lg); B=re.search(r'\b(?:BLOCK|BLK)\s+0*(\d+)',lg)
    if L and L.group(1)==lm.group(1).upper() and (not bm or (B and B.group(1)==bm.group(1))): return 'match_lot'
    return 'lot_mismatch'
  return 'name_only'
c=collections.Counter()
for r in R: r['check']=chk(r); c[r['check'].split('(')[0]]+=1
print(dict(c))
random.seed(202); S=random.sample(R,20)
for r in S: print(r['permit_number'],'|',r['project_name'][:55],'|',r['situs'][:45],'|',r['legal'][:60],'|',r['state_cd'],'|',r['check'])
w=csv.DictWriter(open(sys.argv[1].replace('.csv','-checked.csv'),'w',newline=''),fieldnames=list(R[0]));w.writeheader();w.writerows(R)
