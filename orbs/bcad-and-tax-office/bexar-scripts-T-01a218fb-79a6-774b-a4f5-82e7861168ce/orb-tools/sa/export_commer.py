"""Export the COMMER-only (c) other-zip and (b) typo links, one row per SA legacy permit, disjoint from #188,
the seven earlier exports and each other. A permit that (c) and (b) link to different properties is dropped;
one they link to the same property goes to the (c) file.
Usage: export_commer.py <sa-work-dir> <export-dir>  -> counts JSON"""
import collections, gzip, json, sys

w, x = sys.argv[1:3]
rc = {}
for l in open(f"{w}/rows_full.jsonl"):
    r = json.loads(l); rc[r['A/P #']] = r['Res/Com'].strip()
taken, have = set(), set()
for f in ('links_base.jsonl', 'links_188new.jsonl'):
    for l in open(f"{w}/shared/{f}"):
        y = json.loads(l); taken.add(y['ap']); have.add(y['pid'])
for f in ('links-c-nozip', 'links-a-nozip', 'links-e-highway', 'links-resid-a-zip', 'links-resid-c-otherzip',
          'links-resid-b', 'links-nonum-agree'):
    for l in gzip.open(f"{x}/{f}.jsonl.gz"):
        y = json.loads(l); taken.add(y['ap_number']); have.add(y['bcad_prop_id'])
ORDER = [('c:other-zip', 'links_c.jsonl', 'links-commer-c-otherzip', 'commer-unique-county-other-zip'),
         ('b:edit1-street', 'links_b.jsonl', 'links-commer-b', 'commer-edit1-street')]
cand = collections.defaultdict(dict)
for basis, f, _, _ in ORDER:
    for l in open(f"{w}/{f}"):
        y = json.loads(l)
        if y['basis'] == basis and rc.get(y['ap']) == 'COMMER' and y['ap'] not in taken:
            cand[y['ap']][basis] = y['pid']
conf = {a for a, d in cand.items() if len(set(d.values())) > 1}
files = {o: [] for _, _, o, _ in ORDER}
for a, d in cand.items():
    if a in conf:
        continue
    for basis, _, o, rule in ORDER:
        if basis in d:
            files[o].append((a, d[basis], rule)); break
out = {"conflicts_excluded": len(conf)}
for o, rows in files.items():
    rows.sort(key=lambda t: (len(t[0]), t[0]))
    assert len({a for a, _, _ in rows}) == len(rows)
    with gzip.GzipFile(f"{x}/{o}.jsonl.gz", 'wb', mtime=0) as fh:
        for a, p, rule in rows:
            fh.write((json.dumps({"ap_number": a, "bcad_prop_id": p, "rule": rule}) + "\n").encode())
    props = {p for _, p, _ in rows}
    out[o] = {"permits": len(rows), "properties": len(props), "new_properties": len(props - have)}
    have |= props
out["coverage_pct_after"] = round(100 * len(have) / 752257, 2)
print(json.dumps(out, indent=1))
