"""Link GovPilot OSSF rows that are new since the 2026-11-28 snapshot, with the same rules as the first run."""
import json, sys, duckdb
sys.path.insert(0, '/home/user/workspace/repo/.amp/in/orb-backup/bexar')
from addrmatch import situs_index, match, norm
old = {r['ID'] for r in json.load(open('/tmp/bexar/govpilot/l308.json'))['data']}
new = [r for r in json.load(open(sys.argv[1]))['data'] if r['ID'] not in old]
con = duckdb.connect('/tmp/bexar/bx.duckdb', read_only=True)
idx = situs_index(con)
flags = {p: (a, b) for p, a, b in con.sql("select pid, in202, inp5 from props").fetchall()}
PLACEHOLDER = ('14806 VALENCIA CIR', '2011 SANDY BND')
out = []
for r in new:
    pid, rule, c = match(idx, r['Well Address'])
    if rule not in ('num_street_unique', 'num_street_suffix_unique'): pid = None
    fadd = r.get('FADDRESS') or ''
    real = bool(fadd) and not any(p in fadd.upper() for p in PLACEHOLDER)
    agree = False
    if real and pid:
        p2, r2, _ = match(idx, fadd)
        agree = p2 == pid
    a, b = flags.get(pid, (False, False))
    out.append({'ref': r['Reference No'], 'addr': r['Well Address'], 'fadd': fadd, 'pid': pid, 'rule': rule, 'agree': agree,
                'covered': bool(a or b), 'type': r['Application Type'], 'status': r['Status'],
                'app': r['Application Date'], 'dec': r['Decision Date']})
json.dump(out, open(sys.argv[2], 'w'), indent=1)
for o in out: print(o['ref'], o['status'], o['pid'], o['rule'], o['agree'], o['fadd'][:40], '|', o['addr'])
