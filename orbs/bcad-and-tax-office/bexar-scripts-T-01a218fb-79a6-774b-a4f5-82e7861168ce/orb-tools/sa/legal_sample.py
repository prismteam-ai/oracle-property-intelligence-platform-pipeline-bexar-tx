import json, gzip, random, collections
W='/home/user/bexar-bcad/sa-work/'
geo=set(json.loads(l)['ap'] for l in open(W+'geo/links.jsonl'))
by=collections.defaultdict(list); n=0
for l in gzip.open(W+'tiger/sa-legacy-unmatched.jsonl.gz','rt'):
    r=json.loads(l)
    if r['token_matched'] or r['ap_number'] in geo: continue
    n+=1; by[(r['street_key_raw'],r['zip'])].append(r)
keys=sorted(by); rnd=random.Random(188)
samp=rnd.sample(keys,200)
with open(W+'legal/sample_unmatched.jsonl','w') as f:
    for k in samp:
        r=rnd.choice(by[k]); r['addr_rows']=len(by[k]); f.write(json.dumps(r)+'\n')
print('pool rows',n,'distinct addresses',len(keys))
# holdout
L=[]
for fn in ['shared/links_base.jsonl','shared/links_188new.jsonl']:
    for l in open(W+fn): L.append(l)
rnd2=random.Random(188)
with open(W+'legal/sample_holdout.jsonl','w') as f:
    for l in rnd2.sample(L,100): f.write(l)
json.dump({'pool_rows':n,'distinct_addresses':len(keys)},open(W+'legal/pool.json','w'))
