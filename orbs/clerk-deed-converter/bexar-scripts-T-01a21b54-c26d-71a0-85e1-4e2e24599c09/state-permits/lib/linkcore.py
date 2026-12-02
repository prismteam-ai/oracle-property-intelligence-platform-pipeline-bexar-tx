"""Shared link rules for state-source records: BCAD situs address linking (session matcher match.py plus guards)
and BCAD owner-name tokens for precision checks.

Address rule: street number + street name key (match.key), first within the record's ZIP ("addr+zip"); only when
the record has no valid ZIP, the same key county-wide if it names one situs city ("addr-countywide"). A link needs
exactly one BCAD parcel. Route numbers and directionals that match.key drops must agree with the situs street.
"""
import collections, csv, glob, gzip, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match as M  # noqa: E402

GENERIC = set("""LLC INC CORP CORPORATION COMPANY LTD LIMITED PARTNERSHIP PARTNERS HOLDINGS GROUP TRUST TRUSTEE
THE AND OF FOR AT IN ON TEXAS SAN ANTONIO BEXAR COUNTY CITY STATE HOMES HOME PROPERTIES PROPERTY DEVELOPMENT
DEVELOPERS INVESTMENTS INVESTMENT INVESTORS MANAGEMENT REAL ESTATE REALTY CONSTRUCTION BUILDERS BUILDING
BUILDINGS SERVICES SERVICE ENTERPRISES VENTURES CAPITAL FUND LAND RANCH UNIT PHASE SUBDIVISION CENTER
CENTRE PARK PLAZA SCHOOL DISTRICT INDEPENDENT FAMILY LIVING REVOCABLE ASSOCIATION ASSN NORTH SOUTH EAST WEST
SUITE OFFICE OFFICES STORE STORES SHOPPING RETAIL COMMERCIAL INDUSTRIAL MEDICAL WAREHOUSE AMERICA AMERICAN
NATIONAL UNITED FIRST BANK CHURCH INTERNATIONAL TENANT FINISH REMODEL RENOVATION ADDITION BUILDOUT""".split())

SEP = r"\b(STE|SUITE|UNIT|BLDG|APT)\b"
DIRS = {"N", "S", "E", "W", "NORTH", "SOUTH", "EAST", "WEST", "NE", "NW", "SE", "SW"}


def toks(s):
    """Distinctive name tokens: >= 4 letters, not a generic business or place word."""
    return {t for t in re.sub(r"[^A-Z ]", " ", (s or "").upper()).split() if len(t) >= 4 and t not in GENERIC}


def load_names(names_dir):
    """prop_id -> name tokens of every name BCAD holds for it (lib/bcad_names.py output)."""
    out = {}
    for f in glob.glob(os.path.join(names_dir, "*.jsonl")):
        for l in open(f):
            r = json.loads(l)
            out[r["prop_id"]] = set().union(*[toks(n) for n in r["names"]]) if r["names"] else set()
    return out


def street_numbers(addr):
    """Numbers in the street part after the house number (IH 35, LOOP 1604, FM 78, 'STE 100' cut by M.key)."""
    a = re.sub(r"[^A-Z0-9 ]", " ", (addr or "").upper())
    t = re.split(SEP, a)[0].split()
    return {x for x in t[1:] if re.fullmatch(r"\d+", x)}


def _dirs(s):
    return set(re.sub(r"[^A-Z ]", " ", s.upper()).split()) & DIRS


class Parcels:
    """BCAD parcel polygons (parcel_index.parquet) for point-in-parcel links; bbox (x0, y0, x1, y1) limits the load."""

    def __init__(self, pidx_path, bbox=None):
        import numpy as np
        import pyarrow.parquet as pq
        from shapely import STRtree, from_wkt
        par = pq.read_table(pidx_path, columns=["prop_id", "lat", "lon", "jurisdiction", "polygon"]).to_pylist()
        self.jurisdiction = {p["prop_id"]: p["jurisdiction"] for p in par}
        x0, y0, x1, y1 = bbox or (-180, -90, 180, 90)
        near = [p for p in par if p["polygon"] and p["lon"] is not None and x0 <= p["lon"] <= x1 and y0 <= p["lat"] <= y1]
        self.ids = [p["prop_id"] for p in near]
        self.tree = STRtree(from_wkt(np.array([p["polygon"] for p in near], dtype=object)))

    def in_parcel(self, pt):
        """(lon, lat) -> (prop_id, None) when exactly one polygon holds the point, else (None, miss_reason)."""
        from shapely import points
        hit = sorted({self.ids[i] for i in self.tree.query(points([pt])[0], predicate="within")})
        return (hit[0], None) if len(hit) == 1 else (None, "point-in-no-parcel" if not hit else "point-in-several-parcels")


class Situs:
    def __init__(self, situs_path):
        self.idx = M.load_situs(situs_path)
        self.addr, self.byzip_parcels = {}, collections.defaultdict(list)
        for r in csv.DictReader(gzip.open(situs_path, "rt")):
            self.addr[r["parcel_identifier"]] = r["unnormalized_address"]
            self.byzip_parcels[r["postal_code"][:5]].append(r["parcel_identifier"])

    def link(self, addr, zip5):
        """-> ((prop_id, tier), None) or (None, miss_reason)."""
        k = M.key(addr)
        if not k:
            return None, "no-street-number-or-name"
        res, miss = self._link(zip5, k)
        if res:
            situs_street = self.addr.get(res[0], "").split(",")[0]
            want = street_numbers(addr)
            if want and not want <= street_numbers(situs_street):
                return None, "route-number-differs"
            dw, dh = _dirs(re.split(SEP, (addr or "").upper())[0]), _dirs(situs_street)
            if dw and dh and not (dw & dh):
                return None, "directional-differs"
        return res, miss

    def _link(self, zip5, k):
        byzip, byall = self.idx
        if zip5 and (k, zip5[:5]) in byzip:
            tier, v = "addr+zip", byzip[(k, zip5[:5])]
        elif zip5 and re.fullmatch(r"\d{5}", zip5[:5]):
            return None, "no-situs-match-in-zip"
        else:
            v = byall.get(k, [])
            if not v:
                return None, "no-situs-match"
            if len({c for _, c in v}) != 1:
                return None, "countywide-key-in-several-cities"
            tier = "addr-countywide"
        pids = sorted({p for p, _ in v})
        if len(pids) != 1:
            return None, "ambiguous-several-parcels"
        return (pids[0], tier), None


# Jurisdictions where BRIEF.md does not count first permits (issuer permits exist), federal bases and unknown.
NOT_COUNTED = {"San Antonio", "Converse", "Universal City", "Leon Valley", "Balcones Heights",
               "Fort Sam Houston", "Lackland AFB", "Randolph AFB", None, ""}


def summarize(recs, kept, links, status, published, jurisdiction, names, control_ids):
    """Per-source measurement: link counts, first-permit properties against the published group, and name precision
    (a record name token in BCAD's names for the linked parcel, against a random parcel from control_ids).
    Records carry prop_id, date (ISO) and names."""
    import random
    props = {r["prop_id"] for r in links}
    first = props - published
    rec_toks = [set().union(*map(toks, r["names"])) for r in links]
    conf = sum(1 for r, t in zip(links, rec_toks) if t & names.get(r["prop_id"], set()))
    ctl = sum(1 for t in rec_toks if t & names.get(random.choice(control_ids), set()))
    return {"records": len(recs), "with_date": len(kept), "link_status": dict(status), "linked": len(links),
            "linked_properties": len(props), "first_permit_properties": len(first),
            "first_permit_properties_counted_jurisdictions": len({p for p in first if jurisdiction.get(p) not in NOT_COUNTED}),
            "first_permit_by_jurisdiction": dict(collections.Counter(jurisdiction.get(p) or "unknown" for p in first).most_common()),
            "name_confirmed": round(conf / len(links), 3) if links else None,
            "name_control_random_parcel": round(ctl / len(links), 3) if links else None,
            "dates": {"min": min(r["date"] for r in kept), "max": max(r["date"] for r in kept),
                      "linked_on_jan_1": sum(1 for r in links if r["date"].endswith("-01-01")),
                      "linked_since_2000": sum(1 for r in links if r["date"] >= "2000")} if kept else None}
