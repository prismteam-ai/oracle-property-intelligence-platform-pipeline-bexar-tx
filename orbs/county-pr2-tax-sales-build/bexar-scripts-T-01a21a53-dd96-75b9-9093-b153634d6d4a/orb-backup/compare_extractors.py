"""Transform a sample of capture zips with two scripts zips and compare every output file field by field.
Reports per-file-kind differences and, for differing fields, examples. Also counts tax_<year> files per account.
usage: compare_extractors.py <captures dir> <scripts A (merged)> <scripts B (capture project)> <n> <work dir>
"""
import collections, json, os, random, re, subprocess, sys, zipfile

cap, za, zb, n, work = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
CLI = os.path.expanduser("~/bexar-data/bin/elephant-cli")
env = {**os.environ, "ELEPHANT_SCHEMA_CACHE_DIR": os.path.expanduser("~/bexar-data/converted/_work/schema-cache-pinned"),
       "ELEPHANT_OFFLINE": "1"}
os.makedirs(work, exist_ok=True)
zips = [os.path.join(cap, d, f) for d in sorted(os.listdir(cap)) for f in os.listdir(os.path.join(cap, d))]
random.seed(27)
pick = random.sample(zips, min(n, len(zips)))


def run(src, scripts, tag):
    out = os.path.join(work, f"{os.path.basename(src)[:-4]}.{tag}.zip")
    p = subprocess.run([CLI, "--offline", "transform", "--input-zip", src, "--scripts-zip", scripts, "--output-zip", out],
                       capture_output=True, text=True, env=env)
    if p.returncode:
        return None, (p.stderr or p.stdout)[-200:]
    with zipfile.ZipFile(out) as z:
        files = {m[5:]: json.loads(z.read(m)) for m in z.namelist() if m.startswith("data/")}
    os.remove(out)
    return files, None


kind = lambda f: re.sub(r"_\d+(_\d+)?(_[A-Za-z0-9]+)?\.json$|\.json$", "", f)
st = collections.Counter()
diffs = collections.Counter()
examples = collections.defaultdict(list)
years = collections.Counter()
fail = []
for src in pick:
    a, ea = run(src, za, "a")
    b, eb = run(src, zb, "b")
    if a is None or b is None:
        fail.append((os.path.basename(src), ea, eb)); continue
    st["compared"] += 1
    years[sum(1 for f in a if re.fullmatch(r"tax_\d{4}\.json", f))] += 1
    if set(a) != set(b):
        st["file_set_differs"] += 1
        examples["file_set"].append((os.path.basename(src), sorted(set(a) ^ set(b))[:6]))
    same_all = True
    for f in sorted(set(a) & set(b)):
        if a[f] == b[f]:
            continue
        same_all = False
        ka, kb = a[f], b[f]
        for k in sorted(set(ka) | set(kb)) if isinstance(ka, dict) and isinstance(kb, dict) else ["<whole>"]:
            va, vb = (ka.get(k), kb.get(k)) if k != "<whole>" else (ka, kb)
            if va != vb:
                diffs[(kind(f), k)] += 1
                if len(examples[(kind(f), k)]) < 3:
                    examples[(kind(f), k)].append((os.path.basename(src), f, va, vb))
    st["identical" if same_all and set(a) == set(b) else "differs"] += 1
print(json.dumps({**st, "transform_failures": fail[:10], "tax_files_per_account": dict(sorted(years.items()))}))
for k, v in diffs.most_common():
    print(v, k, json.dumps(examples[k], default=str)[:400])
for e in examples["file_set"][:5]:
    print("file_set", e)
