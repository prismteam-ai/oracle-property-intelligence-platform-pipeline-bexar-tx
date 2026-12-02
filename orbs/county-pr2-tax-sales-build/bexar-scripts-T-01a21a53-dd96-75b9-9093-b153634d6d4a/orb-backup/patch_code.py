"""Apply this orb's local changes to the laptop converter tree (not committed anywhere; the tree is local-only):
  runner/convert.py      CLI_SHA256 = the Linux binary of build 94db3af (the laptop pin is the macOS binary);
                         worker cap = one per core instead of 8 (laptop limit)
  publish/finalize_county.py  --merge option (default merge_county_group.py, unchanged behaviour), CLI threads = cores
  publish/merge_full_county.py  new: the full-county merge for County PR #2
usage: patch_code.py <bexar-convert dir>
"""
import os, shutil, stat, sys

B = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))


def edit(rel, pairs):
    p = os.path.join(B, rel)
    os.chmod(p, os.stat(p).st_mode | stat.S_IWUSR)
    s = open(p).read()
    for a, b in pairs:
        if b in s:
            continue
        if s.count(a) != 1:
            sys.exit(f"{rel}: anchor not found once: {a[:60]!r}")
        s = s.replace(a, b)
    open(p, "w").write(s)


edit("runner/convert.py", [
    ('CLI_SHA256 = "b02756b658e7708ebe788c2e5575bc721b34e5bd99b34348a7bb2ad32445b2d4"',
     'CLI_SHA256 = "fb69fd588b09d729613ec6f1040ffd36284803bf018913e5c0cd081259edaf1b"  # Linux build of 94db3af '
     '(Atlas-pinned tarball sha256 bf795fcd...); laptop pin b02756b6... is the macOS binary'),
    ('    if a.workers > 8:\n        sys.exit("at most 8 workers")',
     '    if a.workers > (os.cpu_count() or 8):\n        sys.exit("at most one worker per core")'),
])
edit("publish/finalize_county.py", [
    ('"TOKIO_WORKER_THREADS": "4"', '"TOKIO_WORKER_THREADS": str(os.cpu_count() or 4)'),
    ('    for k in ("--out", "--published", "--keep", "--gap"):\n        ap.add_argument(k, required=True)\n',
     '    for k in ("--out", "--published", "--keep", "--gap"):\n        ap.add_argument(k, required=True)\n'
     '    ap.add_argument("--merge", default="merge_county_group.py", help="merge script in publish/ (merge_full_county.py: PR #2)")\n'),
    ('os.path.join(HERE, "merge_county_group.py")', 'os.path.join(HERE, a.merge)'),
    ('    ap.add_argument("--merge", default="merge_county_group.py", help="merge script in publish/ (merge_full_county.py: PR #2)")\n',
     '    ap.add_argument("--merge", default="merge_county_group.py", help="merge script in publish/ (merge_full_county.py: PR #2)")\n'
     '    ap.add_argument("--merge-args", default="", help="extra arguments for the merge script, e.g. --consume")\n'),
    ('                        os.path.join(out, "merge-report.json")], capture_output=True, text=True)',
     '                        os.path.join(out, "merge-report.json")] + a.merge_args.split(), capture_output=True, text=True)'),
])
dst = os.path.join(B, "publish", "merge_full_county.py")
if os.path.exists(dst):
    os.chmod(dst, 0o644)
shutil.copy(os.path.join(HERE, "merge_full_county.py"), dst)
os.chmod(dst, 0o755)
print("patched", B)
