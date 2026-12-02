"""Quick gap table: BCAD properties NOT in #199's permit group by jurisdiction x class x year-built band.
Jurisdiction = first CITY OF taxing entity (none = unincorporated). Class from property type + state code:
mobile home (type MH, state M*, A2), residential (A*, B*, E*, O*), land (C*, D*), commercial (F*, J*, G*), other.
Usage: gap_table.py <all.tsv> <permit_pids_199.txt> <out.json>"""
import collections, json, sys

src, havef, out = sys.argv[1:4]
have = set(open(havef).read().split())


def cls(t, sc):
    if t == 'MH' or sc.startswith('M') or sc == 'A2':
        return 'mobile_home'
    c = sc[:1]
    return {'A': 'residential', 'B': 'residential', 'E': 'residential', 'O': 'residential', 'C': 'land', 'D': 'land',
            'F': 'commercial', 'J': 'commercial', 'G': 'commercial'}.get(c, 'other')


def band(y):
    try:
        y = int(y)
    except ValueError:
        return 'no_year'
    if y < 1900:
        return 'no_year'
    return 'pre1980' if y < 1980 else '1980-97' if y < 1998 else '1998-2020' if y <= 2020 else '2021+'


tot, gap = collections.Counter(), collections.Counter()
seg = collections.Counter()
for l in open(src):
    f = l.rstrip('\n').split('\t')
    if len(f) < 9:
        continue
    pid, t, _, sc, _, yb, city = f[:7]
    j = 'SAN ANTONIO' if city == 'CITY OF SAN ANTONIO' else city.replace('CITY OF ', '') if city else 'UNINCORPORATED'
    k = cls(t, sc)
    b = band(yb) if k not in ('land',) else 'no_year'
    tot[(j, k)] += 1
    if pid not in have:
        gap[(j, k)] += 1
        seg[(j, k, b)] += 1
jur = collections.Counter()
for (j, k), v in gap.items():
    jur[j] += v
res = {"total_properties": sum(tot.values()), "without_permit": sum(gap.values()),
       "by_jurisdiction": {j: {"no_permit": v, "all": sum(tot[(j, k)] for k in
                               ('residential', 'commercial', 'land', 'mobile_home', 'other')),
                               **{k: gap[(j, k)] for k in ('residential', 'commercial', 'land', 'mobile_home', 'other')}}
                           for j, v in jur.most_common()},
       "by_class_band": {f"{k}|{b}": v for (k, b), v in sorted(collections.Counter(
           {(k, b): 0 for _ in ()}).items())},
       "top_segments": [[j, k, b, v] for (j, k, b), v in seg.most_common(15)]}
cb = collections.Counter()
for (j, k, b), v in seg.items():
    cb[(('SAN ANTONIO' if j == 'SAN ANTONIO' else 'UNINCORPORATED' if j == 'UNINCORPORATED' else 'SUBURBS'), k, b)] += v
res["by_area_class_band"] = [[a, k, b, v] for (a, k, b), v in sorted(cb.items(), key=lambda t: -t[1])]
json.dump(res, open(out, 'w'), indent=1)
print(json.dumps(res, indent=1))
