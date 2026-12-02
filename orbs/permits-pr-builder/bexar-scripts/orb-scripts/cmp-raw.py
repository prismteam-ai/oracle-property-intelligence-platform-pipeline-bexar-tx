import os, filecmp, json, collections, sys
A = os.path.expanduser("~/bexar-data/converted/_work/sa-permits/prepared")
B = os.path.expanduser("~/bexar-work/raw/prepared")
a, b = set(os.listdir(A)), set(os.listdir(B))
c = collections.Counter(only_v1=len(a - b), only_raw=len(b - a), both=len(a & b))
diff = [f for f in sorted(a & b) if not filecmp.cmp(os.path.join(A, f), os.path.join(B, f), shallow=False)]
c["differ"] = len(diff)
print(dict(c), diff[:5])
extra = sorted(f[:-4] for f in b - a)
open("/tmp/extra-pids.txt", "w").write("\n".join(extra) + "\n")
print("extra examples", extra[:10])
