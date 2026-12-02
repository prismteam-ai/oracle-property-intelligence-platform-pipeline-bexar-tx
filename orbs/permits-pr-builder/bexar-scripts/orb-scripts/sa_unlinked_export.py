"""Unlinked SA legacy (Hansen) rows for the street-rename relink test: in scope (issued <= 2020-11-29),
number not published in #202+#214. usage: sa_unlinked_export.py <rows.jsonl> <out-dir>"""
import collections, csv, gzip, json, os, re, sys
H = os.path.expanduser("~"); sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm, situs_link
idx = situs_link.SitusIndex(f"{H}/bexar-data/atlas/county6/situs.tsv", "norm")
out = sys.argv[2]; cnt = collections.Counter(); why_c = collections.Counter()
with gzip.open(f"{out}/sa-legacy-unlinked.csv.gz", "wt", newline="") as f:
    w = csv.writer(f); w.writerow(["permit_number", "street_key_raw", "zip", "street_number", "street_name_norm", "reason", "n_candidates", "source_xlsx"])
    for line in open(sys.argv[1]):
        r = json.loads(line)
        if r["src"] != "sa-legacy" or r["pub"]:
            continue
        k, z = r["key"], r["zip"]
        m = re.match(r"(\d+[A-Z]?)\s+(.*)", k); num, name = (m[1], m[2]) if m else ("", k)
        cands, basis, why = idx.link(k, z, bool(m))
        why = why or "linkable-by-norm-rule"
        nn = addr_norm.norm(name) if name else ""
        w.writerow([r["n"], k, z, num, nn, why, len(cands), r["file"]])
        why_c[why] += 1
        if why != "linkable-by-norm-rule": cnt[(nn, z)] += 1
with open(f"{out}/sa-legacy-unlinked-streets.tsv", "w") as f:
    f.write("street_name_norm\tzip\trows\n")
    for (n, z), c in cnt.most_common(): f.write(f"{n}\t{z}\t{c}\n")
print(dict(why_c), len(cnt))
