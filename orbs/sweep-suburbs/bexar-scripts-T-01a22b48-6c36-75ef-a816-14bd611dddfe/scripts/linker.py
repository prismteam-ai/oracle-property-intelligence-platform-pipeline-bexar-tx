"""Address -> BCAD property linker over the Atlas County group (#215) situs addresses.
Link only when the normalized (house number, street core) key maps to exactly one property
within the city's ZIP set."""
import re, duckdb, os

BASE = os.path.join(os.path.dirname(__file__), "..", "baseline", "base.duckdb")
SUFFIX = {"RD", "ROAD", "DR", "DRIVE", "ST", "STREET", "AVE", "AV", "AVENUE", "BLVD", "BOULEVARD", "LN", "LANE",
          "CT", "COURT", "PL", "PLACE", "PKWY", "PARKWAY", "CIR", "CIRCLE", "TRL", "TRAIL", "WAY", "HWY", "LOOP",
          "TER", "TERRACE", "PASS", "RUN", "XING", "SQ", "PATH", "BND", "BEND", "CV", "COVE", "PT", "GRV", "HL"}
DIRS = {"N", "S", "E", "W", "NE", "NW", "SE", "SW", "NORTH", "SOUTH", "EAST", "WEST"}


def norm(addr):
    if not addr:
        return None
    a = addr.upper()
    a = re.sub(r"\bIH ?10W\b", "IH 10 W", a.replace("IH-10", "IH 10")).replace("I-10", "IH 10").replace("IH10", "IH 10")
    a = re.split(r",|\s-|-\s|\(|\bSTE\b|\bSUITE\b|\bUNIT|\bAPT|\bBLDG|#", a)[0]
    a = re.sub(r"[^A-Z0-9 ]", " ", a)
    toks = a.split()
    if len(toks) < 2 or not re.fullmatch(r"\d{1,6}[A-Z]?", toks[0]):
        return None
    num, rest = toks[0], toks[1:]
    if rest[:2] == ["IH", "10"]:
        return num + " IH 10"
    if rest and rest[0] in DIRS and len(rest) > 1:
        rest = rest[1:]
    for i, t in enumerate(rest):  # keep the street name up to its suffix
        if t in SUFFIX and i > 0:
            rest = rest[:i]
            break
    while rest and rest[-1] in DIRS and len(rest) > 1:
        rest = rest[:-1]
    return num + " " + " ".join(rest)


class Index:
    def __init__(self, zips):
        con = duckdb.connect(BASE, read_only=True)
        q = "select pid, addr from situs where not from_cad and zip in (%s)" % ",".join("'%s'" % z for z in zips)
        self.idx = {}
        for pid, addr in con.execute(q).fetchall():
            k = norm(addr)
            if k:
                self.idx.setdefault(k, set()).add(pid)
        self.permitted = {r[0] for r in con.execute("select pid from permitted").fetchall()}
        self.addr = {}
        for pid, addr in con.execute(q).fetchall():
            self.addr.setdefault(pid, addr)

    def link(self, addr):
        k = norm(addr)
        if not k:
            return None, "unparsed", k
        s = self.idx.get(k, set())
        if len(s) == 1:
            return next(iter(s)), "unique_address", k
        return None, ("ambiguous" if s else "no_match"), k
