"""Export rule (c) no-zip links (minus b/c conflicts) as gzipped JSONL, one row per SA legacy permit.
Usage: export_c.py <links_b.jsonl> <links_c.jsonl> <shared-dir> <out.jsonl.gz>  -> counts on stdout"""
import collections, gzip, json, sys

lb, lc, sh, out = sys.argv[1:5]
by = collections.defaultdict(set)
for f in (lb, lc):
    for l in open(f):
        x = json.loads(l)
        by[x['ap']].add(x['pid'])
linked = set()
for f in ('links_base.jsonl', 'links_188new.jsonl'):
    for l in open(f"{sh}/{f}"):
        linked.add(json.loads(l)['ap'])
rows = []
for l in open(lc):
    x = json.loads(l)
    if x['basis'] == 'c:no-zip-bare' and len(by[x['ap']]) == 1:
        assert x['ap'] not in linked
        rows.append((x['ap'], x['pid']))
rows.sort(key=lambda t: (len(t[0]), t[0]))
assert len({a for a, _ in rows}) == len(rows)
with gzip.GzipFile(out, 'wb', mtime=0) as fh:
    for ap, pid in rows:
        fh.write((json.dumps({"ap_number": ap, "bcad_prop_id": pid, "rule": "nozip-unique-county"}) + "\n").encode())
print(json.dumps({"permits": len(rows), "properties": len({p for _, p in rows})}))
