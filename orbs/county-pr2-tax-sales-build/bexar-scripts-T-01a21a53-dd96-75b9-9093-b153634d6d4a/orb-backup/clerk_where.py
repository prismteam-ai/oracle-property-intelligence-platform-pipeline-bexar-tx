import pyarrow.parquet as pq, pyarrow.compute as pc, glob, re, collections
B='/home/user/bexar-data/converted/_work/publish/county/pr2b/tables-merged/'
def hosts(t):
    tb=pq.read_table(glob.glob(B+t+'/*.parquet')[0], columns=['source_http_request','property_cid'])
    s=pc.extract_regex(pc.cast(tb['source_http_request'],'string'), r'https?://(?P<h>[^/\\"]+)(?P<p>/[^?\\"]{0,40})')
    c=collections.Counter()
    for r in s.to_pylist(): c[(r or {}).get('h'), re.sub(r'\d+','N',(r or {}).get('p') or '')]+=1
    n=len(set(tb['property_cid'].to_pylist()))
    return c, n
for t in ['deed','file','sales_history','person','company']:
    c,n=hosts(t); print(t, 'rows', sum(c.values()), 'properties', n); [print('   ',k,v) for k,v in c.most_common(6)]
for t in ['deed_has_file','sales_history_has_deed','sales_history_has_person','sales_history_has_company']:
    f=glob.glob(B+t+'/*.parquet')[0]; print(t, pq.ParquetFile(f).metadata.num_rows)
