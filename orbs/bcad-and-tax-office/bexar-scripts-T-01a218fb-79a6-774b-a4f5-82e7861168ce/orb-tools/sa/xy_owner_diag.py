"""Diagnose the opendata-xy owner result: owner agreement by class, unlink reason and year; sample disagreements."""
import collections, json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import surname
w, sa = sys.argv[1:3]
rows = {json.loads(l)['A/P #']: json.loads(l) for l in open(f"{w}/rows_full.jsonl")}
contact = json.load(open(f"{w}/shared/contacts.json")); apps = json.load(open(f"{w}/shared/applicants.json"))
owner, zipof, names = {}, {}, collections.defaultdict(collections.Counter)
for l in open(f"{sa}/shared/owners.tsv"):
    pid, last, person, z = l.rstrip('\n').split('\t'); owner[pid], zipof[pid] = last, z
    if z and person == '1' and last: names[z][last] += 1
c = collections.defaultdict(lambda: [0, 0]); bad = []
for l in open(f"{w}/links_x.jsonl"):
    y = json.loads(l); a = contact.get(y['ap'], ''); s, z = surname(a), zipof.get(y['pid'])
    if not (apps.get(a, 0) <= 3 and s and z and 1 <= names[z][s] <= 3): continue
    r = rows[y['ap']]; ok = owner.get(y['pid']) == s
    for k in (r['Res/Com'], r['reason'], r['Iss. Date'][:4], r['A/P Type']):
        c[k][0] += ok; c[k][1] += 1
    if not ok: bad.append((y['ap'], r['A/P Type'], r['reason'], a, owner.get(y['pid']), y['pid'], r['Str#'] + ' ' + r['Str Name'], r['Iss. Date']))
for k, (g, n) in sorted(c.items(), key=lambda t: -t[1][1])[:30]: print(f"{k:45s} {g}/{n} {100*g/n:.0f}%")
random.seed(188)
for b in random.sample(bad, 15): print(b)
