"""Export the RESID-only (b), (c) other-zip, (a) with-zip links and the no-number ParcelKey+Loc agreeing links,
one row per SA legacy permit, disjoint from #188, the earlier exports and each other.
A permit linked by several of b/c/a to different properties is dropped (conflict); one linked by several to
the same property goes to the first file in the order a-zip, c-otherzip, b.
Usage: export_resid.py <sa-work-dir> <export-dir>  -> counts JSON"""
import collections, gzip, json, sys

w, x = sys.argv[1:3]
rc = {}
for l in open(f"{w}/rows_full.jsonl"):
    r = json.loads(l); rc[r['A/P #']] = r['Res/Com'].strip()
taken = set()
for f in ('links_base.jsonl', 'links_188new.jsonl'):
    for l in open(f"{w}/shared/{f}"):
        taken.add(json.loads(l)['ap'])
for f in ('links-c-nozip', 'links-a-nozip', 'links-e-highway'):
    for l in gzip.open(f"{x}/{f}.jsonl.gz"):
        taken.add(json.loads(l)['ap_number'])
ORDER = [('a:cosa-pip', 'links_a.jsonl', 'links-resid-a-zip', 'resid-cosa-point-in-parcel-zip'),
         ('c:other-zip', 'links_c.jsonl', 'links-resid-c-otherzip', 'resid-unique-county-other-zip'),
         ('b:edit1-street', 'links_b.jsonl', 'links-resid-b', 'resid-edit1-street')]
cand = collections.defaultdict(dict)
for basis, f, _, _ in ORDER:
    for l in open(f"{w}/{f}"):
        y = json.loads(l)
        if y['basis'] == basis and rc.get(y['ap']) == 'RESID' and y['ap'] not in taken:
            cand[y['ap']][basis] = y['pid']
conf = {a for a, d in cand.items() if len(set(d.values())) > 1}
files = {o: [] for _, _, o, _ in ORDER}
for a, d in cand.items():
    if a in conf:
        continue
    for basis, _, o, rule in ORDER:
        if basis in d:
            files[o].append((a, d[basis], rule)); break
used = {a for a, d in cand.items() if a not in conf}
files['links-nonum-agree'] = []
for l in open(f"{w}/links_l.jsonl"):
    y = json.loads(l); dt = y['detail']
    if dt['parcelkey_pid'] and dt['parcelkey_pid'] == dt['loc_pid'] and y['ap'] not in taken:
        assert y['ap'] not in used
        files['links-nonum-agree'].append((y['ap'], y['pid'], 'nonumber-parcelkey-loc-agree'))
out = {"conflicts_excluded": len(conf)}
for o, rows in files.items():
    rows.sort(key=lambda t: (len(t[0]), t[0]))
    assert len({a for a, _, _ in rows}) == len(rows)
    with gzip.GzipFile(f"{x}/{o}.jsonl.gz", 'wb', mtime=0) as fh:
        for a, p, rule in rows:
            fh.write((json.dumps({"ap_number": a, "bcad_prop_id": p, "rule": rule}) + "\n").encode())
    out[o] = {"permits": len(rows), "properties": len({p for _, p, _ in rows})}
print(json.dumps(out, indent=1))
