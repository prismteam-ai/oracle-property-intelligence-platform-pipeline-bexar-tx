"""Oracle conditions a-g on the one-edit candidates (one_edit_measure.py already applies d). Writes accepted links by class,
the 30-link hand-check draw, and links files for the SA / BuildSA builds. usage: one_edit_stage.py <one-edit dir>"""
import collections, json, os, random, sys
H = os.path.expanduser("~"); D = sys.argv[1]
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm  # noqa: E402
DIRS = set(addr_norm.DIR_ABBR) | {"NORTH", "SOUTH", "EAST", "WEST"}
SUF = set(addr_norm.SUFFIXES.values()) | set(addr_norm.SUFFIXES)
N = f"{H}/bexar-in/next"

def edit(a, b):
    """(position in a, char of a or '', char of b or '') of the single edit turning a into b."""
    if len(a) == len(b):
        i = next(i for i in range(len(a)) if a[i] != b[i]); return i, a[i], b[i]
    if len(a) > len(b):
        i = next((i for i in range(len(b)) if a[i] != b[i]), len(b)); return i, a[i], ""
    i = next((i for i in range(len(a)) if a[i] != b[i]), len(a)); return i, "", b[i]

def classify(printed, situs_st):
    a, b = printed, situs_st
    ta, tb = a.split(), b.split()
    if any(x in DIRS for x in set(ta) ^ set(tb)): return "drop:a_directional"
    i, ca, cb = edit(a, b)
    if (ca + cb).isdigit() or any(c.isdigit() for c in (a[max(0, i - 1):i + 2] + b[max(0, i - 1):i + 2])): return "drop:b_digit"
    if ca in " -" and cb in " -": return "space_hyphen"
    # suffix token: the edit falls in a final token that is a suffix word (either side)
    def last_tok_span(s): return s.rfind(" ") + 1
    if len(ta) > 1 and (i >= last_tok_span(a) and ta[-1] in SUF or i >= last_tok_span(b) and tb[-1] in SUF): return "drop:b_suffix"
    if ta[-1] != tb[-1] and (ta[-1] in SUF or tb[-1] in SUF) and len(ta) == len(tb) and ta[:-1] == tb[:-1]: return "drop:b_suffix"
    name = lambda t: "".join(t[:-1] if len(t) > 1 and t[-1] in SUF else t)
    if min(len(name(ta)), len(name(tb))) < 5: return "drop:c_short_name"
    return "letter"

C = [json.loads(l) for l in open(f"{D}/candidates.jsonl")]
for x in C:
    x["printed_street"] = " ".join(addr_norm.norm(x["key"]).split()[1:])
    x["class"] = classify(x["printed_street"], x["matched_street"])
ok = [x for x in C if not x["class"].startswith("drop")]
print(json.dumps({"classes": collections.Counter(x["class"] for x in C)}))
json.dump([x for x in C if x["class"].startswith("drop")], open(f"{D}/dropped_by_conditions.json", "w"), indent=0)
with open(f"{D}/accepted.jsonl", "w") as f:
    for x in ok: f.write(json.dumps(x) + "\n")
# f. 30 hand-check links: 15 letter changes on first-permit properties, 15 more from the rest (one per permit)
rng = random.Random(20261202)
lf = [x for x in ok if x["class"] == "letter" and x["first_vs_236"]]
a = rng.sample(lf, min(15, len(lf))); rest = [x for x in ok if x not in a]; b = rng.sample(rest, 30 - len(a))
pick = a + b
print(json.dumps({"draw_first_permit": sum(x["first_vs_236"] for x in pick), "draw_letter": sum(x["class"] == "letter" for x in pick)}))
with open(f"{D}/handcheck30.jsonl", "w") as f:
    for x in pick: f.write(json.dumps(x) + "\n")
