import pyarrow.parquet as pq, collections, re, sys
A='/home/user/bexar-data/atlas/county5/'
ad=pq.read_table(A+'county_address.parquet',columns=['unnormalized_address','street_number','street_name','street_suffix_type','postal_code','request_identifier','property_cid']).to_pylist()
c=collections.Counter(); ex=collections.defaultdict(list)
for r in ad:
    u=(r['unnormalized_address'] or '')
    for pat in [r'\bUNIT\b',r'\bAPT\b',r'#',r'\bSTE\b',r'\bBLDG\b',r'\bSP\b']:
        if re.search(pat,u): c[pat]+=1; ex[pat].append(u) if len(ex[pat])<4 else None
print(len(ad),c); [print(k,v) for k,v in ex.items()]
print(ad[0]); print(ad[1])
pr=pq.read_table(A+'county_property.parquet',columns=['property_type','structure_form','ownership_estate_type','property_usage_type','property_legal_description_text']).to_pylist()
print(collections.Counter(r['ownership_estate_type'] for r in pr).most_common(8))
print(collections.Counter(r['structure_form'] for r in pr).most_common(12))
lg=[r['property_legal_description_text'] for r in pr if r['property_legal_description_text'] and re.search(r'CONDO|UNIT',r['property_legal_description_text'])]
print(len(lg)); print(lg[:8])
