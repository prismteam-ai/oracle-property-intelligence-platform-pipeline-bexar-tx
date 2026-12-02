"""Helotes MGO rows the main linker + suffix rule leave unmatched -> the part 7 one-edit rule, unchanged:
candidate from one_edit_measure.rule (number+zip equal a situs, street one character edit away, one street, one parcel, the
printed street not itself in the zip), then one_edit_stage.classify (Oracle conditions a-g). Both are loaded from the part 7
scripts (definitions only). usage: helotes_oneedit.py <mgo-helotes dir>"""
import collections, json, os, sys
S = os.path.dirname(os.path.abspath(__file__)); D = sys.argv[1]
g = {"__name__": "m"}
src = open(f"{S}/one_edit_measure.py").read().split("pi = pq.read_table")[0]
sys.argv = ["x", "/tmp/oneedit-scratch"]; exec(compile(src, "one_edit_measure.py", "exec"), g)
src2 = open(f"{S}/one_edit_stage.py").read().split("C = [json.loads")[0]
sys.argv = ["x", "/tmp/oneedit-scratch"]; exec(compile(src2, "one_edit_stage.py", "exec"), g)
import re
out, why = [], collections.Counter()
for u in map(json.loads, open(f"{D}/sfx/unlinked_unmatched.jsonl")):
    a = re.split(r"\s+-\s|\(|#", u["address"])[0]
    pid, r = g["rule"](a, (u["zip"] or "")[:5])
    if not pid: why[r] += 1; continue
    printed = " ".join(g["addr_norm"].norm(a).split()[1:]); matched = r.split(":", 1)[1]
    cls = g["classify"](printed, matched); why[cls] += 1
    if not cls.startswith("drop"):
        out.append(dict(u, bcad_prop_id=pid, rule="situs_street_one_edit_unique", one_edit_class=cls, printed_street=printed,
                        matched_street=matched))
os.makedirs(f"{D}/oneedit", exist_ok=True)
with open(f"{D}/oneedit/links.jsonl", "w") as f:
    for x in out: f.write(json.dumps(x) + "\n")
print(dict(why)); [print(x["permit_number"], x["address"], "->", x["bcad_prop_id"], x["matched_street"], x["one_edit_class"]) for x in out]
