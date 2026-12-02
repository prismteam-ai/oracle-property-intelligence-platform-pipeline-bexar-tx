"""Export the SA legacy rows still unmatched (1998-2021, unmatched after #188, not linked by any earlier rule or
export; the scope of rule_u.py/alias.py) and the ap_numbers the token rule matched.
Usage: export_unmatched.py <sa-work> <export-dir> <token links.jsonl> <out-dir>"""
import glob, gzip, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import bare_key, raw_key  # noqa: E402
w, x, tf, od = sys.argv[1:5]
done = set()
for f in glob.glob(f"{w}/links_*.jsonl") + glob.glob(f"{w}/shared/links_*.jsonl"):
    for l in open(f):
        done.add(json.loads(l)['ap'])
for f in glob.glob(f"{x}/links-*.jsonl.gz"):
    for l in gzip.open(f):
        done.add(json.loads(l)['ap_number'])
tok = {json.loads(l)['ap']: json.loads(l)['pid'] for l in open(tf)}
n = 0
with gzip.GzipFile(f"{od}/sa-legacy-unmatched.jsonl.gz", 'wb', mtime=0) as fh:
    for l in open(f"{w}/shared/unl.jsonl"):
        r = json.loads(l)
        if r['reason'] != 'unmatched' or r['A/P #'] in done or not ('1998' <= r['Iss. Date'][-4:] <= '2021'):
            continue
        k = raw_key(r)
        g = lambda f: (r.get(f) or '').strip()
        fh.write((json.dumps({"ap_number": r['A/P #'], "house_number": g('Str#'), "predir": g('PreDir'),
                              "street_name": g('Str Name'), "suffix": g('Suffix'), "postdir": g('PostDir'),
                              "street_key_raw": k, "street_key_bare": bare_key(k), "zip": g('Zip'), "loc": g('Loc'),
                              "issue_date": g('Iss. Date'), "res_com": g('Res/Com'),
                              "token_matched": r['A/P #'] in tok}) + "\n").encode())
        n += 1
with open(f"{od}/sa-legacy-token-matched-ap.txt", 'w') as fh:
    fh.write('\n'.join(sorted(tok, key=lambda a: (len(a), a))) + '\n')
print(json.dumps({"rows": n, "token_matched": len(tok)}))
