"""Field-inventory diff: every leaf field of each linked Clerk row vs the transformed sample."""
import json,glob,os,zipfile,re,collections,sys
T='/tmp/bexar-transform-clerk'
# where each raw field went: mapped -> lexicon path; link -> used only as link evidence; gap(c) -> no lexicon home; meta -> portal/rendering metadata, not a record fact
RULES=[
 (r'^docNumber$|^instrumentNumber$|^documentNumber$|^docNumberRange$','mapped','deed.instrument_number (+link: BCAD deed_num)'),
 (r'^instrumentDate$','mapped','sales_history.ownership_transfer_date'),
 (r'^recordedDate$','gap','recorded date: sales_history has one date slot (instrument date used, as BCAD deed_dt)'),
 (r'^recordedTime$','gap','recorded time: no lexicon field'),
 (r'^docType$|^docTypeCode$','mapped','file.document_type ConveyanceDeed*; filter DEED only'),
 (r'^ocrText$','mapped','deed.deed_type / file.document_type / sale_type from printed title (first 199 chars only)'),
 (r'^parties\[\]\.(name|type)$|^grantee\[\]$','mapped','grantee -> person|company via sales_history_has_person|company'),
 (r'^grantor\[\]$','gap','grantor: lexicon has no seller role on sales_history relationships'),
 (r'^parties\[\]\.(partyTypeCode|isDirect|nameCompletion.*|overflowMsg)$','meta','index direct/indirect flags, search tokens'),
 (r'^book$|^volume$|^page$|^bookVolumePage$|^volumeInt$|^pageInt$','mapped','deed.book/volume/page (+link: BCAD deed_book_id/page)'),
 (r'^docId$|^id$','mapped','file.original_url https://bexar.tx.publicsearch.us/doc/<docId>'),
 (r'^legalDescription\[\]$|^legals\[\]\..*$|^lot\[\]$|^block\d?\[\]$|^township\[\]$','link','legal (NCB/subdivision/lot/block/survey/abstract/acres): candidate evidence only; no home without a property entity'),
 (r'^propAddress\[\]\..*$|^propertyAddress\[\]$','link','property address: candidate evidence only; seed address comes from BCAD situs'),
 (r'^consideration$','gap','consideration = companion loan amount, never purchase_price_amount; no lexicon field'),
 (r'^returnAddress(\[\])?\..*$','gap','return-to mailing name/address: not a party role in the lexicon'),
 (r'^marginalReferences\[\]\..*$|^marginalReferencesCount$','gap','marginal references (related instruments): no deed-to-deed relationship in the lexicon'),
 (r'^pageCount$','gap','page count: no file/deed field'),
 (r'^images\[\]\..*$|^imageId$|^thumbnail$|^downloadLink$|^attachments\[\]','meta','image ids / signed thumbnail / paid download link; not public assets'),
 (r'^(year|docVersion|metadataVersion|docGroup|rsId|isSecured|inWorkflow|contentModifiedAt|highlights.*|remaining.*|parcel\[\]|createdAt|updatedAt)$','meta','portal metadata'),
]
def leaves(x,p=''):
    if isinstance(x,dict):
        for k,v in x.items(): yield from leaves(v,f'{p}.{k}' if p else k)
    elif isinstance(x,list):
        for v in x: yield from leaves(v,p+'[]')
    elif x not in (None,'',[]): yield p,x
tot=collections.Counter(); per=[]; unclassified=set(); gaps=collections.Counter()
for z in sorted(glob.glob(f'{T}/inputs/[0-9]*.zip')):
    pid=os.path.basename(z)[:-4]; cap=json.loads(zipfile.ZipFile(z).read('captures/clerk-deeds.html'))
    out=' '.join(open(f).read() for f in glob.glob(f'{T}/samples/{pid}/*.json'))
    c=collections.Counter()
    for cp in cap['captures']:
        for r in cp['rows']:
            for path,val in leaves(r):
                for rx,cls,why in RULES:
                    if re.search(rx,path): break
                else: cls,why='UNCLASSIFIED',path; unclassified.add(path)
                c[cls]+=1; tot[cls]+=1
                if cls=='gap': gaps[why]+=1
            # spot-check mapped values really appear in output
            assert r['docNumber'] in out, pid
            gs=[p['name'] for p in r.get('parties',[]) if p.get('type')=='grantee' and p.get('name')]
            ents=[json.load(open(f)) for f in glob.glob(f'{T}/samples/{pid}/person_*.json')+glob.glob(f'{T}/samples/{pid}/company_*.json')]
            print('  ',pid,r['docNumber'],'grantees',len(gs),'entities',len(ents),'date',r.get('instrumentDate'),'->',json.load(open(f'{T}/samples/{pid}/sales_history_1.json'))['ownership_transfer_date'])
    per.append((pid,dict(c)))
for p in per: print(p)
print('TOTAL',dict(tot)); print('UNCLASSIFIED',sorted(unclassified)); print('GAPS',dict(gaps))
