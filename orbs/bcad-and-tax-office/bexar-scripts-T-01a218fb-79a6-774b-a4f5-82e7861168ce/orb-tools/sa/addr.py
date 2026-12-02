"""Address keys for SA legacy permits vs BCAD situs: the #188 rules (raw, USPS Pub 28 C1/C2
normalized, suffix-less 'bare') plus helpers for the candidate rules."""
import collections

# USPS Publication 28, Appendix C1 (street suffixes): every listed spelling -> standard abbreviation.
C1_RAW = """
ALLEY ALY ALLEE ALLY|ANNEX ANX ANEX ANNX|ARCADE ARC|AVENUE AVE AV AVEN AVENU AVN AVNUE|BAYOU BYU BAYOO|
BEACH BCH|BEND BND|BLUFF BLF BLUF|BLUFFS BLFS|BOTTOM BTM BOT BOTTM|BOULEVARD BLVD BOUL BOULV|BRANCH BR BRNCH|
BRIDGE BRG BRDGE|BROOK BRK|BROOKS BRKS|BURG BG|BURGS BGS|BYPASS BYP BYPA BYPAS BYPS|CAMP CP CMP|CANYON CYN CANYN CNYN|
CAPE CPE|CAUSEWAY CSWY CAUSWA|CENTER CTR CEN CENT CENTR CENTRE CNTER CNTR|CENTERS CTRS|CIRCLE CIR CIRC CIRCL CRCL CRCLE|
CIRCLES CIRS|CLIFF CLF|CLIFFS CLFS|CLUB CLB|COMMON CMN|COMMONS CMNS|CORNER COR|CORNERS CORS|COURSE CRSE|COURT CT|
COURTS CTS|COVE CV|COVES CVS|CREEK CRK|CRESCENT CRES CRSENT CRSNT|CREST CRST|CROSSING XING CRSSNG|CROSSROAD XRD|
CROSSROADS XRDS|CURVE CURV|DALE DL|DAM DM|DIVIDE DV DIV DVD|DRIVE DR DRIV DRV|DRIVES DRS|ESTATE EST|ESTATES ESTS|
EXPRESSWAY EXPY EXP EXPR EXPRESS EXPW|EXTENSION EXT EXTN EXTNSN|EXTENSIONS EXTS|FALL FALL|FALLS FLS|FERRY FRY FRRY|
FIELD FLD|FIELDS FLDS|FLAT FLT|FLATS FLTS|FORD FRD|FORDS FRDS|FOREST FRST FORESTS|FORGE FRG FORG|FORGES FRGS|FORK FRK|
FORKS FRKS|FORT FT FRT|FREEWAY FWY FREEWY FRWAY FRWY|GARDEN GDN GARDN GRDEN GRDN|GARDENS GDNS GRDNS|GATEWAY GTWY GATEWY GATWAY GTWAY|
GLEN GLN|GLENS GLNS|GREEN GRN|GREENS GRNS|GROVE GRV GROV|GROVES GRVS|HARBOR HBR HARB HARBR HRBOR|HARBORS HBRS|HAVEN HVN|
HEIGHTS HTS HT|HIGHWAY HWY HIGHWY HIWAY HIWY HWAY|HILL HL|HILLS HLS|HOLLOW HOLW HLLW HOLLOWS HOLWS|INLET INLT|ISLAND IS ISLND|
ISLANDS ISS ISLNDS|ISLE ISLE ISLES|JUNCTION JCT JCTION JCTN JUNCTN JUNCTON|JUNCTIONS JCTS JCTNS|KEY KY|KEYS KYS|KNOLL KNL KNOL|
KNOLLS KNLS|LAKE LK|LAKES LKS|LAND LAND|LANDING LNDG LNDNG|LANE LN|LIGHT LGT|LIGHTS LGTS|LOAF LF|LOCK LCK|LOCKS LCKS|
LODGE LDG LDGE LODG|LOOP LOOP LOOPS|MALL MALL|MANOR MNR|MANORS MNRS|MEADOW MDW|MEADOWS MDWS MDW MEDOWS|MEWS MEWS|MILL ML|
MILLS MLS|MISSION MSN MISSN MSSN|MOTORWAY MTWY|MOUNT MT MNT|MOUNTAIN MTN MNTAIN MNTN MOUNTIN MTIN|MOUNTAINS MTNS MNTNS|NECK NCK|
ORCHARD ORCH ORCHRD|OVAL OVAL OVL|OVERPASS OPAS|PARK PARK PRK|PARKS PARK|PARKWAY PKWY PARKWY PKWAY PKY|PARKWAYS PKWY PKWYS|PASS PASS|
PASSAGE PSGE|PATH PATH PATHS|PIKE PIKE PIKES|PINE PNE|PINES PNES|PLACE PL|PLAIN PLN|PLAINS PLNS|PLAZA PLZ PLZA|POINT PT|
POINTS PTS|PORT PRT|PORTS PRTS|PRAIRIE PR PRR|RADIAL RADL RAD RADIEL|RAMP RAMP|RANCH RNCH RANCHES RNCHS|RAPID RPD|RAPIDS RPDS|
REST RST|RIDGE RDG RDGE|RIDGES RDGS|RIVER RIV RVR RIVR|ROAD RD|ROADS RDS|ROUTE RTE|ROW ROW|RUE RUE|RUN RUN|SHOAL SHL|SHOALS SHLS|
SHORE SHR SHOAR|SHORES SHRS SHOARS|SKYWAY SKWY|SPRING SPG SPNG SPRNG|SPRINGS SPGS SPNGS SPRNGS|SPUR SPUR|SPURS SPUR|SQUARE SQ SQR SQRE SQU|
SQUARES SQS SQRS|STATION STA STATN STN|STRAVENUE STRA STRAV STRAVEN STRAVN STRVN STRVNUE|STREAM STRM STREME|STREET ST STRT STR|
STREETS STS|SUMMIT SMT SUMIT SUMITT|TERRACE TER TERR|THROUGHWAY TRWY|TRACE TRCE TRACES|TRACK TRAK TRACKS TRK TRKS|TRAFFICWAY TRFY|
TRAIL TRL TRAILS TRLS|TRAILER TRLR TRLRS|TUNNEL TUNL TUNEL TUNLS TUNNELS TUNNL|TURNPIKE TPKE TRNPK TURNPK|UNDERPASS UPAS|UNION UN|
UNIONS UNS|VALLEY VLY VALLY VLLY|VALLEYS VLYS|VIADUCT VIA VDCT VIADCT|VIEW VW|VIEWS VWS|VILLAGE VLG VILL VILLAG VILLG VILLIAGE|
VILLAGES VLGS|VILLE VL|VISTA VIS VIST VST VSTA|WALK WALK WALKS|WALL WALL|WAY WAY WY|WAYS WAYS|WELL WL|WELLS WLS
"""
C1 = {}
for grp in C1_RAW.replace("\n", "").split("|"):
    t = grp.split()
    if not t:
        continue
    std = t[1]
    for v in t:
        C1.setdefault(v, std)
SUFFIXES = set(C1.values())
# USPS Publication 28, Appendix C2 (directionals)
C2 = {"NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W", "NORTHEAST": "NE", "NORTHWEST": "NW",
      "SOUTHEAST": "SE", "SOUTHWEST": "SW", "N": "N", "S": "S", "E": "E", "W": "W", "NE": "NE", "NW": "NW",
      "SE": "SE", "SW": "SW"}
DIRS = set(C2.values())


def raw_key(r):  # build-prepared.py street_key
    return ' '.join(r.get(k, '').strip() for k in ('Str#', 'PreDir', 'Str Name', 'Suffix', 'PostDir') if r.get(k, '').strip())


def norm_tokens(key):
    """Calibrated to #188 (within 57 of 1.88M rows): dots dropped, C2 on the token after the number
    and on the last token, C1 on the last token or on the one before a trailing directional."""
    t = [x.replace('.', '') for x in key.upper().replace(',', ' ').split()]
    t = [x for x in t if x]
    i = 1 if t and t[0][:1].isdigit() else 0
    t = t[:i] + [C2.get(x, x) if (k == i or k == len(t) - 1) else x for k, x in enumerate(t[i:], start=i)]
    if len(t) > i + 1 and t[-1] in C1:
        t[-1] = C1[t[-1]]
    elif len(t) > i + 2 and t[-1] in DIRS and t[-2] in C1:
        t[-2] = C1[t[-2]]
    return t


def norm_key(key):
    return ' '.join(norm_tokens(key))


def bare_key(key):
    """normalized key without its suffix (suffix = last token, or the one before a post-directional)"""
    t = norm_tokens(key)
    if not t:
        return ''
    i = 1 if t[0][:1].isdigit() else 0
    j = len(t) - 1
    if t[j] in DIRS and j - 1 > i:
        j -= 1
    if j > i + (1 if len(t) > i and t[i] in DIRS else 0) and t[j] in SUFFIXES:
        t = t[:j] + t[j + 1:]
    return ' '.join(t)


def edit1(a, b):
    """True when a and b differ by exactly one insert, delete, substitution or adjacent swap."""
    if a == b:
        return False
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        d = [k for k in range(la) if a[k] != b[k]]
        return len(d) == 1 or (len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]])
    if la > lb:
        a, b = b, a
    for k in range(len(b)):
        if b[:k] + b[k + 1:] == a:
            return True
    return False


class Situs:
    def __init__(self, path):
        self.raw = collections.defaultdict(list)      # (raw key, zip) -> [pid] (list, as the build)
        self.raw_nozip = collections.defaultdict(set)
        self.norm = collections.defaultdict(set)
        self.norm_nozip = collections.defaultdict(set)
        self.bare = collections.defaultdict(set)
        self.pid_zip = {}
        for line in open(path):
            k, z, pid, _ = line.rstrip('\n').split('\t')
            self.raw[(k, z)].append(pid)
            self.raw_nozip[k].add(pid)
            n = norm_key(k)
            self.norm[(n, z)].add(pid)
            self.norm_nozip[n].add(pid)
            self.bare[(bare_key(k), z)].add(pid)
            self.pid_zip[pid] = z


def link188(r, S):
    """#188 rules in order -> (basis or None, reason, candidates)."""
    k, z = raw_key(r), r['Zip'].strip()
    c = S.raw.get((k, z), []) if z else sorted(S.raw_nozip.get(k, []))
    if len(c) == 1:
        return ('street+zip' if z else 'street-unique-no-zip'), None, c
    if c:
        return None, 'ambiguous:raw', c
    if not r['Str#'].strip():
        return None, 'no-street-number', []
    n = norm_key(k)
    c = sorted(S.norm.get((n, z), ())) if z else sorted(S.norm_nozip.get(n, ()))
    if len(c) == 1:
        return ('normalized:street+zip' if z else 'normalized:street-unique-no-zip'), None, c
    if c:
        return None, 'ambiguous:normalized', c
    if z:
        c = sorted(S.bare.get((bare_key(k), z), ()))
        if len(c) == 1:
            return 'bare-street+zip', None, c
        if c:
            return None, 'ambiguous:bare', c
    return None, 'unmatched', []


# Applicant surname, shared by precision.py and rules_d.py
import re as _re
CONTR = _re.compile(r"\b(INC|LLC|L L C|CO|CORP|CORPORATION|COMPANY|LTD|LP|CONST|CONSTR|CONSTRUCTION|CONTRACTOR|CONTRACTORS|"
                   r"CONTRACTING|ROOF|ROOFING|ROOFERS|PLUMB|PLUMBING|ELEC|ELECTRIC|ELECTRICAL|HOMES|HOME|BUILD|BUILDER|"
                   r"BUILDERS|BUILDING|SERVICE|SERVICES|SVC|SVCS|ENTERPRISE|ENTERPRISES|AIR|HEATING|COOLING|AC|A/C|HVAC|"
                   r"MECHANICAL|POOL|POOLS|FENCE|FENCING|SOLAR|SIGN|SIGNS|REMODEL|REMODELING|RENOVATION|RENOVATIONS|"
                   r"DEVELOPMENT|DEVELOPERS|GROUP|PARTNERS|DBA|DESIGN|DESIGNS|SYSTEMS|INDUSTRIES|PROPERTIES|MANAGEMENT|"
                   r"CITY|ISD|CHURCH|SCHOOL|COUNTY|TEXAS|SA|SAN ANTONIO|SAWS|CPS|ENERGY|ASSOC|ASSOCIATES|DISTRICT|"
                   r"TRUST|BANK|USA|AMERICA|AMERICAN|NATIONAL|INTERNATIONAL|GENERAL|COMMERCIAL|RESIDENTIAL|REPAIR|"
                   r"INSTALL|INSTALLATION|CONCRETE|FOUNDATION|PAINTING|WATER|IRRIGATION|LANDSCAPE|LANDSCAPING|"
                   r"SPRINKLER|SECURITY|ALARM|GLASS|WINDOW|WINDOWS|DOOR|DOORS|STEEL|IRON|METAL|DEMOLITION|MOVERS|"
                   r"TECH|TECHNOLOGIES|SOLUTIONS|SUPPLY|OWNER|OWNERS|SELF|HOMEOWNER|N/A|NA|NONE|UNKNOWN|AND|&)\b")
SUFX = {"JR", "SR", "II", "III", "IV", "MR", "MRS", "MS", "DR"}


def surname(a):
    if not a or any(ch.isdigit() for ch in a) or CONTR.search(a):
        return None
    if ',' in a:
        t = a.split(',')[0].split()
    else:
        t = [x for x in a.replace('.', ' ').split() if x not in SUFX]
    if len(t) < (1 if ',' in a else 2):
        return None
    s = t[-1] if ',' not in a else t[-1]
    return s if len(s) >= 2 and s.isalpha() else None


# Highway road ids (rule e)
DROP = {"N", "S", "E", "W", "NE", "NW", "SE", "SW", "NORTH", "SOUTH", "EAST", "WEST", "ACCESS", "ACC", "RD", "ROAD",
        "FRONTAGE", "FRTG", "EXPWY", "EXPY", "EXPRESSWAY", "FWY", "FREEWAY", "FRWY", "SVC", "SERVICE", "THE"}
USN = {"281", "87", "181", "90"}
BARE = {"410": "LP", "1604": "LP", "10": "IH", "35": "IH", "37": "IH", "281": "US"}


def road(name):
    s = _re.sub(r"\b(I|IH|US|LP|SH|FM)-?(\d+)\b", r"\1 \2", name.upper().replace('.', ' ').replace('-', ' '))
    t = [x for x in s.split() if x not in DROP]
    j = ' '.join(t)
    m = _re.fullmatch(r"(?:IH|I H|I|INTERSTATE(?: HWY| HIGHWAY)?) (\d+)", j)
    if m: return f"IH {m[1]}"
    m = _re.fullmatch(r"(?:LOOP|LP) (\d+)", j)
    if m: return f"LP {m[1]}"
    m = _re.fullmatch(r"FM (\d+)", j)
    if m: return f"FM {m[1]}"
    m = _re.fullmatch(r"(?:US|U S)(?: HWY| HIGHWAY)? (\d+)", j)
    if m: return f"US {m[1]}"
    m = _re.fullmatch(r"(?:SH|STATE HWY|STATE HIGHWAY|ST HWY) (\d+)", j)
    if m: return f"SH {m[1]}"
    m = _re.fullmatch(r"(?:HWY|HIGHWAY) (\d+)", j)
    if m: return f"{'US' if m[1] in USN else 'SH'} {m[1]}"
    if j in BARE: return f"{BARE[j]} {j}"
    if j in ("MILITARY DR", "MILITARY HWY", "MILITARY HIGHWAY", "MILITARY"): return "MILITARY"
    return None


def split(key):
    t = key.split(' ', 1)
    return (t[0], t[1]) if len(t) == 2 and t[0].isdigit() else (None, None)


# Even-odd point-in-polygon over all rings (rule a)
def inside(x, y, rings):
    c = False
    for ring in rings:
        j = len(ring) - 1
        for i in range(len(ring)):
            xi, yi = ring[i]; xj, yj = ring[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                c = not c
            j = i
    return c
