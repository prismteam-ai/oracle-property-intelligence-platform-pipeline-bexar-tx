"""Properties that have at least one record of a class: distinct properties in a CountyTables edge table.

A class table's row count says how many sales, tax or permit records a county has, not how many properties have
one. The edge tables say which property each record belongs to (`from_cid`), so the number of distinct `from_cid`
in property_has_sales_history is the number of properties with at least one sale. Row counts are in the manifest;
distinct counts need the Parquet file itself, read here with DuckDB (the only non-standard dependency of the
county-coverage scripts, and optional: without it a count stays unknown, it never falls back to rows).

  local(tables_dir)        a converted county on the mining machine (repair/<county>/convert-*/tables)
  remote(cid, budget)      a published manifest, by downloading its edge-table parts from the public gateway

Both return {class table: distinct properties} for the edge tables that exist, e.g. {'sales_history': 213457}.
"""
import glob, json, os, tempfile, time, urllib.request

GATEWAY = 'https://ipfs.filebase.io/ipfs'
# Class table -> the edge table that ties its records to properties.
EDGES = {'sales_history': 'property_has_sales_history', 'tax': 'property_has_tax',
         'property_improvement': 'property_has_property_improvement'}


def available():
    try:
        import duckdb  # noqa: F401
        return True
    except ImportError:
        return False


def distinct_properties(paths):
    import duckdb
    files = ', '.join("'" + p.replace("'", "''") + "'" for p in paths)
    return duckdb.connect().execute(f'SELECT count(DISTINCT from_cid) FROM read_parquet([{files}])').fetchone()[0]


def local(tables_dir):
    counts = {}
    for cls, edge in EDGES.items():
        parts = sorted(glob.glob(os.path.join(tables_dir, edge, '*.parquet')))
        if parts:
            counts[cls] = distinct_properties(parts)
    return counts


def fetch(url, path, attempts=5):
    for i in range(attempts):
        if i:
            time.sleep(5 * 2 ** i)
        try:
            with urllib.request.urlopen(url, timeout=300) as r, open(path, 'wb') as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            return
        except Exception:  # gateway 429s and timeouts: back off and retry
            continue
    raise RuntimeError(f'could not download {url}')


def edge_bytes(manifest):
    return sum(p.get('bytes', 0) for edge in EDGES.values()
               for p in ((manifest.get('tables') or {}).get(edge) or {}).get('parts', []))


def remote(cid, budget_bytes=None):
    """Counts for a published manifest, or None when its edge tables are larger than the budget left (the caller
    tries again on a later run). Whole files are downloaded one at a time: the gateway rate-limits range reads."""
    with urllib.request.urlopen(f'{GATEWAY}/{cid}?format=raw', timeout=90) as r:
        manifest = json.loads(r.read())
    size = edge_bytes(manifest)
    if budget_bytes is not None and size > budget_bytes:
        return None, size
    counts = {}
    with tempfile.TemporaryDirectory() as tmp:
        for cls, edge in EDGES.items():
            parts = ((manifest.get('tables') or {}).get(edge) or {}).get('parts', [])
            paths = []
            for n, part in enumerate(parts):
                paths.append(os.path.join(tmp, f'{edge}-{n}.parquet'))
                fetch(f'{GATEWAY}/{part["cid"]["/"]}', paths[-1])
            if paths:
                counts[cls] = distinct_properties(paths)
                for p in paths:
                    os.remove(p)
    return counts, size
