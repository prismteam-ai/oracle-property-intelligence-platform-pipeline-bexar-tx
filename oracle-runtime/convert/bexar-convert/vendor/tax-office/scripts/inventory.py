"""Field inventory of ACT levy/detail pages, independent of the transform (regex over the
trimmed container). Usage: inventory.py <inputs-dir> <out.json>"""
import html as H, json, os, re, sys, zipfile
def cells(seg):
    return [(m.group(1), re.sub(r"\s+", " ", H.unescape(re.sub(r"<!--.*?-->|<[^>]+>", " ", m.group(2), flags=re.S))).strip())
            for m in re.finditer(r'<td[^>]*data-label="([^"]+)"[^>]*>(.*?)</td>', seg, re.S)]
def rows(seg):
    return [cells(r) for r in re.findall(r"<tr>(.*?)</tr>", seg, re.S) if "data-label" in r]
def detail_pairs(h):
    t = re.sub(r"<!--.*?-->", "", h, flags=re.S)
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    parts = [re.sub(r"\s+", " ", H.unescape(x)).strip() for x in re.split(r"<[^>]+>", t)]
    parts = [p for p in parts if p]
    pairs = []
    for i, p in enumerate(parts):
        if p.endswith(":") and i + 1 < len(parts) and not parts[i + 1].endswith(":"):
            pairs.append((p[:-1], parts[i + 1]))
    return pairs, parts
res = {}
for f in sorted(os.listdir(sys.argv[1])):
    rid = f[:-4]; doc = json.loads(zipfile.ZipFile(os.path.join(sys.argv[1], f)).read("input.json"))
    lv = doc["levy"]["response"]
    tables = re.findall(r"<table.*?</table>", lv, re.S)
    yr = rows(tables[0]) if tables else []
    jr = [r for t in tables[1:] for r in rows(t)]
    totals = re.findall(r"Total Amount for Roll Year (\d{4}) is:\s*</?\w*>?\s*\$?([\d,.()]+)", re.sub(r"<[^>]+>", " ", lv))
    notes = sorted(set(re.sub(r"\s+", " ", H.unescape(x)).strip() for x in re.findall(r"<b>(.*?)</b>", lv, re.S)))
    pairs, parts = detail_pairs(doc["detail"]["response"])
    res[rid] = {"year_rows": yr, "jur_rows": jr, "totals": totals, "levy_notes": notes, "detail_pairs": pairs}
json.dump(res, open(sys.argv[2], "w"), indent=1)
labels = sorted({l for r in res.values() for row in r["year_rows"] for l, _ in row})
jl = sorted({l for r in res.values() for row in r["jur_rows"] for l, _ in row})
dl = sorted({l for r in res.values() for l, _ in r["detail_pairs"]})
ex = sorted({c for r in res.values() for row in r["year_rows"] for l, v in row if l == "Exemptions" for c in v.split()})
jn = sorted({v for r in res.values() for row in r["jur_rows"] for l, v in row if l == "Jurisdiction Name"})
print("year-row labels", labels); print("jur-row labels", jl); print("detail labels", dl)
print("exemption codes", ex); print("jurisdictions", jn)
print("notes", sorted({n for r in res.values() for n in r["levy_notes"]}))
for rid, r in res.items():
    ys = [dict(x)["Year"] for x in r["year_rows"]]
    print(rid, len(ys), ys[-1] if ys else None, ys[0] if ys else None, "jur years", sorted({dict(x)["Roll Year"] for x in r["jur_rows"]}))
