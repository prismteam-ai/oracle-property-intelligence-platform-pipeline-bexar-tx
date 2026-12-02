# Grantee-name lever, step 2: match target new-plat lots to Clerk deeds by subdivision + grantee/owner name.
# usage: python3 -I grantee_match.py <targets.txt> <owners.jsonl>[,<owners2.jsonl>...] <out.json> [holdout]
import sys, json, re, collections, datetime
sys.path.insert(0, '/home/user/workspace/repo/.amp/in/orb-backup/bexar')
from grantee_index import target_key
import duckdb

STOP = {'AND','JR','SR','II','III','EST','OF','THE','LLC','INC','ET','AL','UX','TRUST','TR','TRUSTEE','LP','LTD','TEXAS','HOMES','HOME','CO','COMPANY','SAN','ANTONIO','CITY','COUNTY','INVESTMENTS','INVESTMENT','PROPERTIES','PROPERTY','HOLDINGS','GROUP','REAL','ESTATE','BANK','CHURCH','PARTNERS','DEVELOPMENT','LAND','RANCH','ASSOCIATION','FUND','CAPITAL','MANAGEMENT','REVOCABLE','LIVING','FAMILY','NATIONAL','SERIES','USA','AMERICA','FIRST','HOUSING','AUTHORITY'}
def toks(s): return {t for t in re.sub(r'[^A-Z ]', ' ', (s or '').upper()).split() if len(t) > 2 and t not in STOP}
def dt(s):
    for f in ('%m/%d/%Y',):
        try: return datetime.datetime.strptime((s or '').strip(), f)
        except Exception: pass
    return None
CUT = datetime.datetime(2025, 1, 1)

targets, ownp, outp = sys.argv[1], sys.argv[2], sys.argv[3]
c = duckdb.connect('/tmp/bx/bx.duckdb', read_only=True)
tids = set(open(targets).read().split())
own = {}
for f in ownp.split(','):
    for l in open(f):
        r = json.loads(l); own[r['pid']] = r
# key uniqueness across every #197 property
keys = {}; kcount = collections.Counter(); fam = collections.defaultdict(set); udi = set()
for pid, legal in c.sql("select pid, legal from p").fetchall():
    k = target_key(legal)
    if all(k): kcount[k] += 1; fam[k].add(pid)
    if 'UNDIVIDED' in (legal or '').upper(): udi.add(pid)
    if pid in tids: keys[pid] = k
linked_other = collections.defaultdict(set)
for dn, links in c.sql("select docNumber, cast(links as varchar) from clerk where links is not null").fetchall():
    for p in json.loads(links): linked_other[dn].add(p)
idx = collections.defaultdict(list)
for l in open('/tmp/bx/grantee_idx.jsonl'):
    r = json.loads(l); idx[r['sub']].append(r)

stat = collections.Counter(); hits = {}
for p in sorted(tids):
    k = keys.get(p)
    if not k or not all(k): stat['no_full_key'] += 1; continue
    family = fam[k]; via = 'unique_key'
    if kcount[k] != 1:
        if not (family & udi): stat['key_not_unique'] += 1; continue
        via = 'udi_family'
    o = own.get(p)
    if not o or o.get('status') not in (200, None) and not o.get('owner_full_name'): stat['no_owner'] += 1; continue
    if (o.get('conf') or o.get('confidential_flag')) == 'T': stat['confidential'] += 1; continue
    name = o.get('owner') or o.get('owner_full_name')
    bt = toks(name); need = min(2, len(bt))
    if not need: stat['owner_no_tokens'] += 1; continue
    s, b, lot = k
    ok = {}
    for r in idx.get(s, []):
        if r['blk'] != b or lot not in r['lots']: continue
        if all(re.fullmatch(r'(THE )?PUBLIC', g.strip().upper()) for g in r['grantee']) or not r['grantee']: continue  # dedication, not a sale
        if linked_other.get(r['doc']) and not (linked_other[r['doc']] & family): continue
        ge = any(len(bt & toks(g)) >= need for g in r['grantee'])
        gr = (dt(r['rec']) or CUT) >= CUT and any(len(bt & toks(g)) >= need for g in r['grantor'])
        if ge or gr: ok[r['doc']] = dict(rec=r['rec'], inst=r['inst'], grantee=r['grantee'][:3], grantor=r['grantor'][:3], role='grantee' if ge else 'grantor_recent', lots=len(r['lots']), via=via)
    if not ok: stat['no_deed'] += 1; continue
    stat['hit'] += 1; hits[p] = dict(owner=name, key=k, via=via, deeds=ok)
print(dict(stat))
json.dump(hits, open(outp, 'w'))
