import json,re,collections
rows=json.load(open('/tmp/bexar-transform-clerk/work/all_rows.json'))
deeds=[r for r in rows.values() if r['docType']=='DEED']
def ocr(r): return (r.get('ocrText') or '').upper()
def names(r,t): return [p['name'] for p in r.get('parties',[]) if p.get('type')==t and p.get('name')]
CO=re.compile(r'\b(LLC|L L C|INC|LP|L P|LTD|TRUST|TR|BANK|CORP|CORPORATION|COMPANY|CO|HOMES|PARTNERS|PARTNERSHIP|CITY OF|COUNTY|STATE OF|ESTATE|EST|ASSOCIATION|ASSN|FUND|HOLDINGS|PROPERTIES|INVESTMENTS|MORTGAGE|FEDERAL|NATIONAL|SECRETARY|AUTHORITY|DISTRICT|ISD|CHURCH|MINISTRIES|FOUNDATION|GROUP|VENTURES|BUILDERS|DEVELOPMENT|REALTY|CAPITAL|SERVICES|ENTERPRISES)\b')
cats=collections.OrderedDict([
 ('builder_llc_to_persons_legal_only', lambda r: not r.get('propAddress') and any(CO.search(n) for n in names(r,'grantor')) and names(r,'grantee') and not any(CO.search(n) for n in names(r,'grantee')) and r['year']>=2025),
 ('persons_to_trust_addr', lambda r: r.get('propAddress') and any('TRUST' in n for n in names(r,'grantee')) and not any(CO.search(n) for n in names(r,'grantor'))),
 ('substitute_trustee', lambda r: 'SUBSTITUTE TRUSTEE' in ocr(r) and r.get('propAddress')),
 ('gift_deed', lambda r: 'GIFT DEED' in ocr(r) and r.get('propAddress')),
 ('executor', lambda r: 'EXECUTOR' in ocr(r) and r.get('propAddress')),
 ('quitclaim', lambda r: re.search('QUIT ?CLAIM',ocr(r)) and r.get('propAddress')),
 ('transfer_on_death', lambda r: 'TRANSFER ON DEATH' in ocr(r) and r.get('propAddress')),
 ('correction', lambda r: 'CORRECTION' in ocr(r)),
 ('deed_in_lieu', lambda r: 'DEED IN LIEU' in ocr(r)),
 ('three_plus_grantees', lambda r: len(names(r,'grantee'))>=3 and r.get('propAddress')),
 ('company_to_company', lambda r: r.get('propAddress') and all(CO.search(n) for n in names(r,'grantor')+names(r,'grantee')) and names(r,'grantee')),
 ('government_grantee', lambda r: any(re.search(r'CITY OF|STATE OF TEXAS|COUNTY OF|BEXAR COUNTY',n) for n in names(r,'grantee'))),
 ('opr_volume_page_1990s', lambda r: r.get('bookVolumePage','--/--/--')!='--/--/--' and 1985<=r['year']<2000),
 ('opr_volume_page_2000', lambda r: r.get('bookVolumePage','--/--/--')!='--/--/--' and r['year']==2000),
 ('survey_acreage', lambda r: any((l.get('legalType') or '').lower()=='survey' for l in r.get('legals',[])) and r['year']>=2020),
 ('suffix_jr', lambda r: any(re.search(r'\bJR\b',n) for n in names(r,'grantee')) and r.get('propAddress')),
 ('condo_unit', lambda r: re.search(r'\bUNIT\b|CONDO',' '.join(l.get('description','') or '' for l in r.get('legals',[])).upper()) and r.get('propAddress')),
 ('marginal_reference', lambda r: r.get('marginalReferences') and r.get('propAddress') and r['year']>=2020),
 ('special_warranty_vendor_lien_addr', lambda r: 'VENDOR' in ocr(r) and r.get('propAddress') and r.get('consideration')),
 ('pre1900_placeholder', lambda r: r['year']<1900),
])
picked=collections.OrderedDict()
for c,f in cats.items():
  cands=[r for r in deeds if f(r) and str(r['docId']) not in {str(x['docId']) for x in picked.values()}]
  cands.sort(key=lambda r:(-r['year'],r['docId']))
  picked[c]=cands[0] if cands else None
  print(c, len(cands), cands[0]['docNumber'] if cands else None, cands[0]['recordedDate'] if cands else '', (cands[0].get('propertyAddress') or [''])[0][:50] if cands else '')
json.dump({c:(str(r['docId']) if r else None) for c,r in picked.items()},open('/tmp/bexar-transform-clerk/work/picked.json','w'),indent=1)
