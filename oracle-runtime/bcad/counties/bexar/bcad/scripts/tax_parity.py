"""Field-by-field parity of the Tax-group records between two transformed sample sets
(full-detail vs light). Non-tax files must be byte-identical. Tax records are matched by
year, lines (tax_exemption) by (year, entity code), jurisdictions by name; every field is
compared, source_http_request differences are reported separately (they must differ: light
years come from a different request). Usage: tax_parity.py <samples-full> <samples-light>"""
import collections, json, os, re, sys

A, B = sys.argv[1:3]
TAX = re.compile(r"^(tax_\d{4}|tax_exemption_.*|tax_jurisdiction_\d+)\.json$")


def load(d):
    out = {"tax": {}, "line": {}, "jur": {}, "other": {}}
    names = {}
    for f in os.listdir(d):
        if not f.endswith(".json"):
            continue
        raw = open(os.path.join(d, f), "rb").read()
        if TAX.match(f):
            o = json.loads(raw)
            if f.startswith("tax_exemption_"):
                y, cd = f[len("tax_exemption_"):-5].split("_", 1)
                out["line"][(int(y), cd)] = o
            elif f.startswith("tax_jurisdiction_"):
                out["jur"][o.get("jurisdiction_name")] = o
                names[f] = o.get("jurisdiction_name")
            else:
                out["tax"][int(f[4:8])] = o
        elif not f.startswith(("relationship_", "bafkrei")):
            out["other"][f] = raw
    return out


def cmp(a, b, where, diffs, prov):
    for k in sorted(set(a) | set(b)):
        if k == "source_http_request":
            if a.get(k) != b.get(k):
                prov[(where[0], (a.get(k) or {}).get("url", "").rsplit("/", 1)[-1], (b.get(k) or {}).get("url", "").rsplit("/", 1)[-1])] += 1
            continue
        if a.get(k, "<absent>") != b.get(k, "<absent>"):
            diffs.append((*where, k, a.get(k, "<absent>"), b.get(k, "<absent>")))


diffs, prov, other_diff, count = [], collections.Counter(), [], collections.Counter()
props = sorted(set(os.listdir(A)) & set(os.listdir(B)))
for p in props:
    a, b = load(os.path.join(A, p)), load(os.path.join(B, p))
    for f in set(a["other"]) | set(b["other"]):
        if a["other"].get(f) != b["other"].get(f):
            other_diff.append((p, f))
    for kind in ("tax", "line", "jur"):
        for key in sorted(set(a[kind]) | set(b[kind]), key=str):
            count[kind] += 1
            if key not in a[kind] or key not in b[kind]:
                diffs.append((kind, p, key, "<record>", "present" if key in a[kind] else "absent", "present" if key in b[kind] else "absent"))
                continue
            cmp(a[kind][key], b[kind][key], (kind, p, key), diffs, prov)
by = collections.Counter((d[0], d[3]) for d in diffs)
print(json.dumps({"properties": len(props), "records_compared": dict(count), "non_tax_files_differing": len(other_diff),
                  "field_differences": len(diffs), "by_record_and_field": {f"{k[0]}.{k[1]}": v for k, v in by.items()},
                  "provenance_differences": {f"{k[0]}: {k[1]} -> {k[2]}": v for k, v in prov.items()}}, indent=1))
for d in diffs:
    print("DIFF", d[0], d[1], d[2], d[3], "full=", json.dumps(d[4])[:60], "light=", json.dumps(d[5])[:60])
for o in other_diff[:10]:
    print("NON-TAX DIFF", o)
