import json,collections,sys
W=sys.argv[1]
S={'AVENUE':'AVE','BOULEVARD':'BLVD','CIRCLE':'CIR','COURT':'CT','COVE':'CV','DRIVE':'DR','LANE':'LN','PARKWAY':'PKWY','PLACE':'PL','ROAD':'RD','STREET':'ST','TRAIL':'TRL','TERRACE':'TER','HIGHWAY':'HWY','WAY':'WAY','CREEK':'CRK','RIDGE':'RDG','HILL':'HL','HILLS':'HLS','BEND':'BND','BLUFF':'BLF','VALLEY':'VLY','POINT':'PT','FOREST':'FRST','CANYON':'CYN','CROSSING':'XING','HEIGHTS':'HTS','MEADOW':'MDW','MEADOWS':'MDWS','PASS':'PASS','PATH':'PATH','RUN':'RUN','SPRINGS':'SPGS','SPRING':'SPG','VIEW':'VW','VISTA':'VIS','PARK':'PARK','SQUARE':'SQ','LOOP':'LOOP','GLEN':'GLN','GROVE':'GRV','HOLLOW':'HOLW','LAKE':'LK','OAKS':'OAKS','PLAZA':'PLZ','TRACE':'TRCE','WALK':'WALK','ROW':'ROW','CREST':'CRST','KNOLL':'KNL','LANDING':'LNDG','MANOR':'MNR','MILL':'ML','PRAIRIE':'PR','RANCH':'RNCH','SUMMIT':'SMT','TRACE':'TRCE','VILLAGE':'VLG','WOODS':'WDS','EXPRESSWAY':'EXPY','FREEWAY':'FWY'}
D={'NORTH':'N','SOUTH':'S','EAST':'E','WEST':'W'}
def norm(a):
    t=a.upper().replace('.','').replace(',',' ').split()
    t=[D.get(x,x) for x in t]
    if len(t)>2 and t[-1] in S: t[-1]=S[t[-1]]
    return ' '.join(t)
idx=collections.defaultdict(set); idx_nozip=collections.defaultdict(set)
for l in open(f'{W}/situs.tsv'):
    p=l.rstrip('\n').split('\t')
    if len(p)<3: continue
    k=norm(p[0]); idx[(k,p[1])].add(p[2]); idx_nozip[k].add(p[2])
c=collections.Counter()
for l in open(f'{W}/unlinked.jsonl'):
    r=json.loads(l)
    if r['reason']!='unmatched': continue
    k=norm(r['key']); z=r.get('zip') or ''
    m=idx.get((k,z))
    if m and len(m)==1: c['now_unique_street+zip']+=1
    elif m: c['now_ambiguous']+=1
    elif len(idx_nozip.get(k,()))==1: c['now_unique_no_zip']+=1
    else: c['still_unmatched']+=1
print(dict(c))
import random
random.seed(1); smp=[]
streets=collections.defaultdict(set)
for (k,z) in idx: 
    s=k.split(' ',1)
    if len(s)==2: streets[(s[1],z)].add(s[0])
cc=collections.Counter()
for l in open(f'{W}/unlinked.jsonl'):
    r=json.loads(l)
    if r['reason']!='unmatched': continue
    k=norm(r['key']); z=r.get('zip') or ''
    if idx.get((k,z)) or len(idx_nozip.get(k,()))==1: continue
    s=k.split(' ',1)
    if len(s)<2 or not s[0].isdigit(): cc['no_number_form']+=1
    elif (s[1],z) in streets: cc['street_exists_number_not']+=1
    else: cc['street_not_in_zip']+=1
    if random.random()<0.00003: smp.append((r['key'],z))
print(dict(cc)); print(smp[:25])
