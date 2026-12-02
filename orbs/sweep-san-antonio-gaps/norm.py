"""Address normalization shared by the SA rename-relink scripts (USPS Pub 28 style)."""
import re

SUF = {
    'STREET': 'ST', 'STR': 'ST', 'AVENUE': 'AVE', 'AV': 'AVE', 'AVN': 'AVE', 'DRIVE': 'DR', 'DRV': 'DR',
    'ROAD': 'RD', 'LANE': 'LN', 'BOULEVARD': 'BLVD', 'BLV': 'BLVD', 'COURT': 'CT', 'CIRCLE': 'CIR',
    'CIRCL': 'CIR', 'PLACE': 'PL', 'PARKWAY': 'PKWY', 'PKY': 'PKWY', 'PARKWY': 'PKWY', 'HIGHWAY': 'HWY',
    'TRAIL': 'TRL', 'TR': 'TRL', 'WAY': 'WAY', 'TERRACE': 'TER', 'TERR': 'TER', 'LOOP': 'LOOP',
    'PASS': 'PASS', 'PATH': 'PATH', 'RUN': 'RUN', 'COVE': 'CV', 'CRESCENT': 'CRES', 'CROSSING': 'XING',
    'SQUARE': 'SQ', 'POINT': 'PT', 'PLAZA': 'PLZ', 'EXPRESSWAY': 'EXPY', 'FREEWAY': 'FWY', 'GLEN': 'GLN',
    'HEIGHTS': 'HTS', 'HILL': 'HL', 'HOLLOW': 'HOLW', 'KNOLL': 'KNL', 'MEADOW': 'MDW', 'MEADOWS': 'MDWS',
    'RIDGE': 'RDG', 'SPRING': 'SPG', 'SPRINGS': 'SPGS', 'VIEW': 'VW', 'VISTA': 'VIS', 'BEND': 'BND',
    'CREEK': 'CRK', 'GROVE': 'GRV', 'PARK': 'PARK', 'ROW': 'ROW', 'WALK': 'WALK', 'ALLEY': 'ALY',
    'LANDING': 'LNDG', 'MANOR': 'MNR', 'OAKS': 'OAKS', 'PINES': 'PNES', 'SPUR': 'SPUR', 'GAP': 'GAP',
    'BLUFF': 'BLF', 'CANYON': 'CYN', 'CAUSEWAY': 'CSWY', 'GARDENS': 'GDNS', 'GATEWAY': 'GTWY',
    'ISLAND': 'IS', 'JUNCTION': 'JCT', 'LAKE': 'LK', 'MILL': 'ML', 'ORCHARD': 'ORCH', 'OVAL': 'OVAL',
    'PEAK': 'PEAK', 'PRAIRIE': 'PR', 'RANCH': 'RNCH', 'SHOALS': 'SHLS', 'SUMMIT': 'SMT', 'VALLEY': 'VLY',
    'VILLAGE': 'VLG', 'WELLS': 'WLS', 'WOODS': 'WDS', 'CRES': 'CRES', 'CROSSROAD': 'XRD',
}
DIR = {'NORTH': 'N', 'SOUTH': 'S', 'EAST': 'E', 'WEST': 'W', 'NORTHEAST': 'NE', 'NORTHWEST': 'NW',
       'SOUTHEAST': 'SE', 'SOUTHWEST': 'SW', 'N.': 'N', 'S.': 'S', 'E.': 'E', 'W.': 'W'}


def norm_street(s):
    """Normalize a street name (no house number) to 'PRE NAME SUF POST'."""
    if not s:
        return ''
    s = s.upper().replace('.', ' ').replace(',', ' ').replace('#', ' ')
    s = re.sub(r'\s+', ' ', s).strip()
    t = s.split(' ')
    t = [DIR.get(x, x) for x in t]
    if len(t) > 1 and t[-1] in SUF:
        t[-1] = SUF[t[-1]]
    elif len(t) > 2 and t[-2] in SUF and t[-1] in ('N', 'S', 'E', 'W', 'NE', 'NW', 'SE', 'SW'):
        t[-2] = SUF[t[-2]]
    return ' '.join(t)


def strip_suffix(s):
    """Base name without directionals and suffix, for rename lookups."""
    t = s.split(' ')
    if t and t[0] in ('N', 'S', 'E', 'W', 'NE', 'NW', 'SE', 'SW') and len(t) > 1:
        t = t[1:]
    if len(t) > 1 and t[-1] in ('N', 'S', 'E', 'W', 'NE', 'NW', 'SE', 'SW'):
        t = t[:-1]
    if len(t) > 1 and t[-1] in set(SUF.values()):
        t = t[:-1]
    return ' '.join(t)


SITUS = re.compile(r'^(\d+)\s*([A-Z])?\s+(.+?),\s*([^,]*),\s*TX\s*(\d{5})?')


def parse_situs(u):
    """'13103 CAMINO CARLOS, SAN ANTONIO, TX 78233' -> (number, street_norm, zip)."""
    if not u:
        return None
    m = SITUS.match(u.upper().strip())
    if not m:
        return None
    return m.group(1), norm_street(m.group(3)), m.group(5) or ''
