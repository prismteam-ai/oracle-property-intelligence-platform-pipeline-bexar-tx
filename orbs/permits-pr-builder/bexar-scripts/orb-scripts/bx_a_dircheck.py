"""Class a candidates: does another parcel's situs equal the printed address with a directional added or removed?"""
import json, os, re, sys, collections
H = os.path.expanduser("~")
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm
D = {"N", "S", "E", "W", "NE", "NW", "SE", "SW"}
def nodir(k):
    t = k.split(); return " ".join([t[0]] + [x for x in t[1:] if x not in D])
by = collections.defaultdict(set)
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    a, z, p, _ = line.rstrip("\n").split("\t")
    k = addr_norm.norm(a.upper().replace(" SAN ANTONIO", "")).split()
    if len(k) >= 2 and re.fullmatch(r"\d+[A-Z]?", k[0]): by[nodir(" ".join(k))].add(p)
xs = [json.loads(l) for l in open(f"{H}/bexar-in/next/bxcomat/corrob/candidates.jsonl") if '"class": "a"' in l]
hit = [x for x in xs if by[nodir(addr_norm.norm(x["address"].upper()))] - {x["pid"]}]
print("class a links", len(xs), "with directional-variant situs elsewhere", len(hit), "props", len({x["pid"] for x in hit}),
      "net-first props", len({x["pid"] for x in hit if x["first_net"]}))
for x in hit[:15]: print(x["src"], x["address"], "->", x["pid"], x["situs"][0], "| others", sorted(by[nodir(addr_norm.norm(x["address"].upper()))] - {x["pid"]})[:4])
