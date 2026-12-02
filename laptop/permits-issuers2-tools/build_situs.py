import pyarrow.parquet as pq, pyarrow.compute as pc, pyarrow as pa, pyarrow.csv as pcsv, sys
A='/Users/utkuozdil/bexar-data/atlas/'
ad=pq.read_table(A+'address.parquet',columns=['cid','street_number','street_pre_directional_text','street_name','street_suffix_type','unit_identifier','city_name','municipality_name','postal_code','latitude','longitude','unnormalized_address'])
pha=pq.read_table(A+'property_has_address.parquet',columns=['property_cid','to_cid'])
cp=pq.read_table(A+'permits/county_property.parquet',columns=['property_cid','parcel_identifier','property_type'])
t=pha.join(ad,keys='to_cid',right_keys='cid').join(cp,keys='property_cid')
t=t.drop(['to_cid'])
pcsv.write_csv(t, sys.argv[1])
print(t.num_rows, t.column_names)
