import json, sys, re, collections, datetime
# usage: hist.py file.json field1,field2,...
f, fields = sys.argv[1], sys.argv[2].split(",")
rows = json.load(open(f))
GAP = []  # named missing ranges given in the task
def rng(a, b):
    y, m = map(int, a.split("-")); y2, m2 = map(int, b.split("-"))
    out = []
    while (y, m) <= (y2, m2):
        out.append(f"{y:04d}-{m:02d}"); m += 1
        if m == 13: y, m = y + 1, 1
    return out
for a, b in [("1999-06", "2000-06"), ("2000-10", "2002-07"), ("2002-10", "2003-03"), ("2005-05", "2005-05"), ("2006-03", "2006-03"), ("2006-06", "2006-06")]:
    GAP += rng(a, b)
def month(v):
    if v is None or v == "" or str(v).strip() == "":
        return None
    if isinstance(v, (int, float)):
        return datetime.datetime.utcfromtimestamp(v / 1000).strftime("%Y-%m")
    m = re.match(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})", str(v))
    if m:
        return f"{int(m.group(3)):04d}-{int(m.group(1)):02d}"
    return "unparsed"
for fld in fields:
    c = collections.Counter(month(r.get(fld)) for r in rows)
    real = sorted(k for k in c if k and k != "unparsed")
    print(f"--- {fld}: n={len(rows)} null={c[None]} unparsed={c['unparsed']} min={real[0] if real else None} max={real[-1] if real else None} months={len(real)}")
    yc = collections.Counter()
    for k in real: yc[k[:4]] += c[k]
    print("   by year:", dict(sorted(yc.items())))
    print("   named-gap months:", {g: c[g] for g in GAP if c[g]}, "| zero in", sum(1 for g in GAP if not c[g]), "of", len(GAP))
    if "-v" in sys.argv:
        print("   all:", {k: c[k] for k in real})
