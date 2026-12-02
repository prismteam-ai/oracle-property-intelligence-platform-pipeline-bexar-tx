"""Build one Transform v2 prepared ZIP per linked BCAD property + an unlinked ledger.
usage: build_inputs.py <out_dir>
Reads: capture/pages/*.json.gz + receipts.json (Clerk), capture/bcad/* + receipts.json (BCAD)."""
import json,gzip,glob,os,re,sys,zipfile,collections
C=os.environ.get('CLERK_CAPTURE','/tmp/bexar-transform-clerk/capture'); OUT=sys.argv[1]; os.makedirs(OUT,exist_ok=True)
crec={r['file']:r for r in json.load(open(f'{C}/pages/receipts.json')) if r.get('ready')}
for extra in glob.glob(f'{C}/pages*/receipts.json'):
    for r in json.load(open(extra)):
        if r.get('ready'): crec[r['file']]=r; r['_dir']=os.path.dirname(extra)
pages=[]
for f,r in crec.items():
    o=json.loads(gzip.open(os.path.join(r.get('_dir',f'{C}/pages'),f)).read())
    req={'method':'GET','url':r['url'],'multiValueQueryString':r['multiValueQueryString']}
    pages.append((req,r['sha256_without_token'],[o['payload']['data']['byHash'][str(k)] for k in o['payload']['data']['byOrder']]))
brec=json.load(open(f'{C}/bcad/receipts.json'))
t0=lambda s:str(s or '').strip().lstrip('0')
def links(row,dh):
    inst=str(row.get('docNumber') or '').strip(); vp=row.get('bookVolumePage','--/--/--')!='--/--/--'
    for d in dh:
        n=str(d.get('deed_num') or '').strip()
        if inst and n and n!='0' and n==inst: return 'bcad-deed_num'
        if vp and t0(d.get('deed_book_id')) and t0(d.get('deed_book_id'))==t0(row.get('volume')) and t0(d.get('deed_book_page'))==t0(row.get('page')): return 'bcad-volume-page'
linked=collections.defaultdict(list); manifest=[]
for pid,rc in brec.items():
    dh=json.load(open(f'{C}/bcad/deeds_{pid}.json')) if os.path.getsize(f'{C}/bcad/deeds_{pid}.json') else []
    det=json.load(open(f'{C}/bcad/detail_{pid}.json'))
    caps=[]
    for req,sha,rows in pages:
        hit=[r for r in rows if r.get('docType')=='DEED' and links(r,dh)]
        for r in hit: linked[str(r['docId'])].append((pid,links(r,dh)))
        if hit: caps.append({'source_http_request':req,'receipt_sha256':sha,'rows':hit})
    if not caps: continue
    dreq={k:rc['detail'][k] for k in ('method','url','multiValueQueryString')}
    addr=re.sub(r'\s+',' ',(det.get('Location') or {}).get('FullAddress') or '').strip()
    z=zipfile.ZipFile(f'{OUT}/{pid}.zip','w',zipfile.ZIP_DEFLATED)
    z.writestr('parcel.json',json.dumps({'parcel_identifier':pid,'request_identifier':pid,'source_http_request':dreq}))
    z.writestr('address.json',json.dumps({'unnormalized_address':addr,'request_identifier':pid,'source_http_request':dreq}))
    z.writestr('captures.json',json.dumps({'captures':[{'name':'clerk-deeds','path':'captures/clerk-deeds.html'},{'name':'bcad-deed-history','path':'captures/bcad-deed-history.html'}]}))
    z.writestr('captures/clerk-deeds.html',json.dumps({'captures':caps}))
    z.writestr('captures/bcad-deed-history.html',open(f'{C}/bcad/deeds_{pid}.json','rb').read())
    z.close()
    manifest.append({'prop_id':pid,'clerk_rows':sum(len(c['rows']) for c in caps),'bcad_legal':(det.get('Values') or {}).get('LegalDescription'),'situs':addr})
# unlinked ledger: every DEED row in the captured pages not linked to a sampled property
unl=[]
for req,sha,rows in pages:
    for r in rows:
        if r.get('docType')=='DEED' and str(r['docId']) not in linked:
            unl.append({'docId':r['docId'],'instrument':r['docNumber'],'recordedDate':r['recordedDate'],'has_address':bool(r.get('propAddress')),'has_volume_page':r.get('bookVolumePage')!='--/--/--','reason':'not-in-sampled-bcad-deed-history'})
json.dump({'linked_props':manifest,'linked_rows':{k:v for k,v in linked.items()},'unlinked_rows':len(unl)},open(f'{OUT}/_manifest.json','w'),indent=1)
json.dump(unl,open(f'{OUT}/_unlinked.json','w'))
print('props',len(manifest),'linked rows',len(linked),'unlinked rows in captured pages',len(unl))
for m in manifest: print(m)
