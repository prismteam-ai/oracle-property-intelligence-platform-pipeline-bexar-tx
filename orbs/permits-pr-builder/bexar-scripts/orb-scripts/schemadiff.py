import json,os,sys
O=os.path.expanduser('~/bexar-data/converted/_work/schema-cache-pinned')
N=os.path.expanduser('~/bexar-data/scratch/schema-latest')
mo=json.load(open(f'{O}/manifest.json')); mn=json.load(open(f'{N}/manifest.json'))
def load(d,c): return json.load(open(f'{d}/{c}.json'))
def walk(a,b,path,out):
    if type(a)!=type(b): out.append((path,'type',str(a)[:80],str(b)[:80])); return
    if isinstance(a,dict):
        for k in set(a)|set(b):
            if k not in a: out.append((path+'/'+k,'added',None,str(b[k])[:120]))
            elif k not in b: out.append((path+'/'+k,'removed',str(a[k])[:120],None))
            else: walk(a[k],b[k],path+'/'+k,out)
    elif isinstance(a,list):
        if all(not isinstance(x,(dict,list)) for x in a+b):
            sa,sb=set(map(str,a)),set(map(str,b))
            if sa!=sb: out.append((path,'list',f'removed {len(sa-sb)}: '+str(sorted(sa-sb)[:5]),f'added {len(sb-sa)}: '+str(sorted(sb-sa)[:5])))
        elif len(a)!=len(b): out.append((path,'len',len(a),len(b)))
        else:
            for i,(x,y) in enumerate(zip(a,b)): walk(x,y,f'{path}[{i}]',out)
    elif a!=b: out.append((path,'value',str(a)[:120],str(b)[:120]))
changed=[k for k in mn if k in mo and mo[k]['ipfsCid']!=mn[k]['ipfsCid']]
print('changed entries',len(changed)); print('new entries',[k for k in mn if k not in mo])
for k in sorted(changed):
    out=[];walk(load(O,mo[k]['ipfsCid']),load(N,mn[k]['ipfsCid']),'',out)
    kinds={}
    for p,t,a,b in out:
        # ignore pure CID reference swaps
        if t=='value' and str(a).startswith('bafkrei') and str(b).startswith('bafkrei'): kinds['cidref']=kinds.get('cidref',0)+1; continue
        kinds.setdefault('other',[]).append((p,t,a,b))
    print(k, mn[k]['type'], 'cidrefs:',kinds.get('cidref',0))
    for x in kinds.get('other',[]): print('   ',x)
