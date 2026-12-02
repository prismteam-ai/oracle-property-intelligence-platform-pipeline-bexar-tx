"""Stage 1 of the unit-addressed / suffix measurement: one JSONL row per in-scope permit of SA legacy,
BuildSA (current + pre-2020 captures) and Leon Valley 2021-2024, with its street key, zip, unit and
whether #202+#214 already publish its number.  usage: unit_rows.py <out.jsonl>
"""
import csv, datetime, glob, importlib.machinery, importlib.util, json, os, re, sys
from multiprocessing import Pool
import pyarrow.parquet as pq

H = os.path.expanduser("~")
TR = f"{H}/code/oracle-bexar-convert/bexar-convert/tracks"
sys.path.insert(0, f"{TR}/sa-permits/lib")
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/vendor/oracle-bexar/common")


def load(name, path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, path))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


SA = load("sab", f"{TR}/sa-permits/build")
BSA = load("bsab", f"{TR}/buildsa-permits/build")
UNIT_LOC = re.compile(r"(?:^|[\s,(])(?:UNIT|APT|APARTMENT|STE|SUITE|#)\s*#?\s*([A-Z]?\d+[A-Z]?(?:-[A-Z0-9]+)?|[A-Z](?:-?\d+)?)\b")


def sa_file(f):
    out = []
    rec = json.load(open(f + ".receipt.json"))
    rows = list(SA.xlsx_rows(f))
    if not rows:
        return out
    hdr = rows[0]
    for vals in rows[1:]:
        r = {h: (vals[j] if j < len(vals) and vals[j] is not None else "") for j, h in enumerate(hdr)}
        d = SA.issued(r)
        if d is None or d > datetime.date(2020, 11, 29):
            continue
        loc = " ".join(str(r.get("Loc", "")).upper().split())
        m = UNIT_LOC.search(loc)
        out.append({"src": "sa-legacy", "n": str(r["A/P #"]).strip(), "key": SA.street_key(r), "zip": str(r["Zip"]).strip(),
                    "unit": m[1] if m else None, "raw": loc, "file": rec["file"]})
    return out


def main():
    pi = pq.read_table(f"{H}/bexar-data/atlas/pi214/property_improvement.parquet", columns=["permit_number", "request_identifier"])
    pub = {str(x).strip() for c in ("permit_number", "request_identifier") for x in pi.column(c).to_pylist() if x}
    o = open(sys.argv[1], "w")
    st = {}
    # SA legacy
    state = json.load(open(f"{H}/bexar-data/sa-permits/state.json"))["windows"]
    files = [os.path.join(f"{H}/bexar-data/sa-permits", w["file"]) for w in state.values() if w.get("status") == "done"]
    seen = set()
    with Pool(15) as p:
        for rows in p.imap_unordered(sa_file, files, chunksize=8):
            for r in rows:
                if r["n"] in seen:
                    continue
                seen.add(r["n"]); r["pub"] = r["n"] in pub
                o.write(json.dumps(r) + "\n"); st["sa-legacy"] = st.get("sa-legacy", 0) + 1
    # BuildSA (both captures, the current one wins on a shared window)
    wins = {}
    for d in ("capture-pre2020", "capture-bsa-all"):
        for f in glob.glob(f"{H}/bexar-data/converted6/{d}/buildsa-raw/*.csv"):
            wins[os.path.basename(f)] = f
    scope = BSA.record_types(); seen = set()
    for b, f in sorted(wins.items()):
        for r in csv.DictReader(open(f, encoding="utf-8-sig", newline="")):
            n = (r.get("Record Number") or "").strip()
            t, s = (r.get("Record Type") or "").strip(), (r.get("Status") or "").strip()
            if not n or n in seen or "TMP" in n or BSA.HANSEN_COPY.match(n) or t not in scope or s in BSA.NOT_ISSUED or "Address" not in r:
                continue
            seen.add(n)
            a = " ".join((r["Address"] or "").upper().split())
            m = re.search(r"(?:,?\s*(?:TX|TEXAS))?(?:,?\s*\b(\d{5})(?:-\d{4})?)?\s*$", a)
            z, a2 = m.group(1) or "", a[:m.start()]
            a2 = BSA.CITY_RE.sub("", a2).strip(" ,")
            if not a2:
                continue
            o.write(json.dumps({"src": "buildsa", "n": n, "street": a2, "zip": z, "raw": r["Address"], "file": b, "pub": n in pub}) + "\n")
            st["buildsa"] = st.get("buildsa", 0) + 1
    # Leon Valley 2021-2024 (held), same scope as lv2124_link.py
    OOS = re.compile(r"SIGN|LIQUOR|PEDDLER|BULK WATER|CERTIFICATE|MAKE READY|PLATTING|IMPERVIOUS|FOOD|GARAGE|ZONING|"
                     r"REGISTRATION|ANIMAL|IMPACT FEE|SHORT TERM|VARIANCE|SPECIFIC USE|TEMPORARY|CONTRACTOR|ALARM PERMIT$|"
                     r"^\s*$|^CONSTRUCTION \(|^\(COMMERCIAL\) BUILDING -$|^\(RESIDENTIAL\) BUILDING -$")
    seen = set()
    for r in csv.DictReader(open(f"{H}/bexar-in/next/lv2124/in/permits_parsed.csv")):
        n = r["project"].strip(); ty = " ".join(r["type"].upper().split())
        if r["file"].startswith("2313/") or n.startswith("PZ-") or OOS.search(ty) or not re.search(r"ISSUED|CLOSED|COMPLETE", r["status"].upper()) or n in seen:
            continue
        seen.add(n)
        a = " ".join((r["address"] or "").upper().replace(".", " ").split())
        m = re.search(r"\b(\d{5})(?:-\d{4})?\s*$", a)
        street = re.sub(r"\s+(LEON VALLEY|SAN ANTONIO)(\s+TX)?\s*\d{0,5}$", "", a.split(",")[0]).strip()
        o.write(json.dumps({"src": "lv2124", "n": n, "street": street, "zip": m[1] if m else "", "raw": r["address"], "file": r["file"],
                            "pub": n in pub}) + "\n")
        st["lv2124"] = st.get("lv2124", 0) + 1
    print(st)


if __name__ == "__main__":
    main()
