"""Address -> BCAD property link for staged sources that print a street address (TDHCA, Olmos Park).

Rules, in order; a later rule runs only when the earlier ones found no candidate, so an ambiguous
match is never resolved by a looser one:
  1-3. the sa-permits rules (../../sa-permits/lib/situs_link.py): street+zip, USPS-normalized,
       bare street key + zip.
  4.   situs rows without a zip whose street key ends in a city name and/or TX
       ("5619 KLESS DR SAN ANTONIO"): the key with that tail removed, exactly one property, and no
       other property in any zip holds that street key.
  5.   only for a source whose config turns it on (link(..., suffix_rule=True)): situs_suffix_omitted_unique
       (../../sa-permits/lib/suffix_omitted.py) on a key every earlier rule left unmatched, in the source's zips.
Units, lots, spaces and suites are removed before matching, so a home in a park links to the park
parcel only when the park address belongs to exactly one property; otherwise it stays unlinked.
"""
import collections
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "sa-permits", "lib"))
import situs_link  # noqa: E402
import suffix_omitted  # noqa: E402

CITY_TAIL = re.compile(
    r"\s+(SAN ANTONIO|CONVERSE|SOMERSET|ELMENDORF|ADKINS|VON ORMY|ATASCOSA|HELOTES|LIVE OAK|UNIVERSAL CITY|"
    r"SCHERTZ|SELMA|CHINA GROVE|ST HEDWIG|SAINT HEDWIG|KIRBY|LEON VALLEY|BOERNE|CASTROVILLE|LYTLE|MACDONA|"
    r"OLMOS PARK|ALAMO HEIGHTS|TERRELL HILLS|BALCONES HEIGHTS|WINDCREST|SHAVANO PARK|CHINA GROVE)?(\s+TX)?$")
UNIT = re.compile(r"\s(UNIT|APT|STE|SUITE|LOT|SPACE|SPC|SITE|TRLR|BLDG|BLD)\b.*$|\s*#.*$|\s*\(.*$")


def street_key(addr):
    """'7500 TALLEY RD., #54' -> ('7500 TALLEY RD', True). None when nothing is left."""
    a = re.sub(r"[.,]", " ", str(addr or "").upper())
    a = " ".join(UNIT.sub("", " ".join(a.split())).split())
    if not a:
        return None
    return a, a.split()[0].isdigit()


class Linker:
    def __init__(self, situs_tsv):
        self.index = situs_link.SitusIndex(situs_tsv)
        self.suffix = suffix_omitted.SuffixOmittedIndex(situs_tsv)
        self.tail = collections.defaultdict(set)
        for line in open(situs_tsv):
            k, z, pid, _ = line.rstrip("\n").split("\t")
            if not z and k[:1].isdigit():
                t = CITY_TAIL.sub("", k)
                if t != k:
                    self.tail[t].add(pid)

    def link(self, addr, zips, suffix_rule=False):
        """-> (pid or None, basis or reason). zips: the source's 5-digit zip(s), tried as one set."""
        sk = street_key(addr)
        if sk is None:
            return None, "blank_address"
        key, has_number = sk
        found, reasons = {}, []
        for z in zips or [""]:
            cands, basis, reason = self.index.link(key, z, has_number)
            if reason is None:
                found[cands[0]] = basis
            elif cands:
                reasons.append(reason)
        if len(found) == 1 and not reasons:
            return next(iter(found.items()))
        if found or reasons:
            return None, "ambiguous"
        t = sorted(self.tail.get(key, ())) if has_number else []
        if len(t) == 1:
            # no other property anywhere (any zip, raw or normalized key) may hold the same street key
            others = (self.index.by_key.get(key, set()) | self.index.n_key.get(situs_link.addr_norm.norm(key), set())) - set(t)
            return (None, "ambiguous") if others else (t[0], "street-city-tail-no-zip")
        if t:
            return None, "ambiguous"
        if suffix_rule and has_number and zips:
            pid, _ = self.suffix.link_zips(CITY_TAIL.sub("", key), zips)
            if pid:
                return pid, suffix_omitted.RULE
        return None, "unmatched"
