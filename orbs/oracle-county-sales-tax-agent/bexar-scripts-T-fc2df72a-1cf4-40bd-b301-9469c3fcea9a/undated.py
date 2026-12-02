import duckdb,json,gzip,collections
c=duckdb.connect('/tmp/bx/bx.duckdb')
und={r[0] for r in c.sql("select pid from undated").fetchall()}
vols=collections.Counter(); kinds=collections.Counter(); n=0
for l in gzip.open('/tmp/bx/f/clerk__bcad-deed-index.jsonl.gz','rt'):
    r=json.loads(l)
    if r['prop_id'] not in und: continue
    n+=1; ds=r.get('deeds') or []
    if not ds: kinds['no_deeds']+=1; continue
    has_num=any((d.get('deed_num') or '').strip() for d in ds); has_vp=[d for d in ds if (d.get('deed_book_id') or '').strip()]
    kinds['has_instrument' if has_num else ('vol_page_only' if has_vp else 'neither')]+=1
    if has_vp:
        v=max(int(d['deed_book_id'].strip()) for d in has_vp if d['deed_book_id'].strip().isdigit()) if any(d['deed_book_id'].strip().isdigit() for d in has_vp) else -1
        vols[(v//1000)*1000]+=1
print(n,kinds); print(sorted(vols.items()))
