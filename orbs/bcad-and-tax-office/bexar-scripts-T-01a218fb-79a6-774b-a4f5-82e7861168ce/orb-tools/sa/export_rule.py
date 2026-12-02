"""Export one rule's links as gzipped JSONL, one row per SA legacy permit, excluding permits already linked
by #188 or by earlier exports.
Usage: export_rule.py <links.jsonl> <basis> <rule-name> <shared-dir> <out.jsonl.gz> [earlier export .jsonl.gz ...]"""
import gzip, json, sys

lf, basis, rule, sh, out, prev = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6:]
linked = set()
for f in ('links_base.jsonl', 'links_188new.jsonl'):
    for l in open(f"{sh}/{f}"):
        linked.add(json.loads(l)['ap'])
earlier = set()
for f in prev:
    for l in gzip.open(f):
        earlier.add(json.loads(l)['ap_number'])
rows, skipped = [], 0
for l in open(lf):
    x = json.loads(l)
    if x['basis'] != basis:
        continue
    assert x['ap'] not in linked
    if x['ap'] in earlier:
        skipped += 1
        continue
    rows.append((x['ap'], x['pid']))
rows.sort(key=lambda t: (len(t[0]), t[0]))
assert len({a for a, _ in rows}) == len(rows)
with gzip.GzipFile(out, 'wb', mtime=0) as fh:
    for ap, pid in rows:
        fh.write((json.dumps({"ap_number": ap, "bcad_prop_id": pid, "rule": rule}) + "\n").encode())
print(json.dumps({"permits": len(rows), "properties": len({p for _, p in rows}), "skipped_in_earlier_exports": skipped}))
