"""Rule situs_suffix_omitted_unique (Oracle ruling T-afc2abf4, 2026-11-30): a permit street key that equals a BCAD situs key
minus its final street suffix ("6650 WALNUT VALLEY" -> "6650 WALNUT VALLEY DR"). Used only for rows every earlier
link rule left unmatched; it fixes names ending in a suffix-like word (VALLEY, HOLLOW, CREEK), which addr_norm.bare cuts.
  a. skip when the base street (pre-directional + name + post-directional, suffix removed) carries more than one suffix
     among all situs rows in the zip;
  b. the permit names no suffix of its own: skip when its last name token is an abbreviation-only suffix (RD, DR, ST...),
     or when the permit read as name + suffix is a BCAD street in the zip (it could be that street);
  c. every other token must be equal (house number, directionals, ordinals); directional words are compared as their
     Pub 28 abbreviations, suffix words as printed;
  d. same zip, exactly one property.
Keys are compared before addr_norm.norm (which would rewrite VALLEY to VLY); units and city names must already be removed.
"""
import collections
import re

import addr_norm

RULE = "situs_suffix_omitted_unique"
FULL = set(addr_norm._table(addr_norm._PRIMARY))
ABBR_ONLY = set(addr_norm.SUFFIXES.values()) - FULL
NUM = re.compile(r"\d+[A-Z]?$")


def _split(tokens):
    """-> (base tuple without house number, standard suffix, suffix index) or None."""
    i = addr_norm._suffix_at(tokens)
    if i is None or not NUM.match(tokens[0]):
        return None
    return tuple(tokens[1:i] + tokens[i + 1:]), addr_norm.SUFFIXES[tokens[i]], i


class SuffixOmittedIndex:
    def __init__(self, situs_tsv):
        self.keys = collections.defaultdict(set)   # (situs tokens minus suffix, zip) -> pids
        self.sufs = collections.defaultdict(set)   # (base street, zip) -> standard suffixes
        for line in open(situs_tsv):
            k, z, pid, _ = line.rstrip("\n").split("\t")
            if not z:
                continue
            t = addr_norm._tokens(k)
            s = _split(t)
            if s:
                self.sufs[(s[0], z)].add(s[1])
                self.keys[(tuple(t[:s[2]] + t[s[2] + 1:]), z)].add(pid)

    def link(self, key, z):
        """-> (pid, None) when the rule links, else (None, reason)."""
        pt = addr_norm._tokens(key)
        if not pt or not NUM.match(pt[0]):
            return None, "no-number"
        c = self.keys.get((tuple(pt), z))
        if not c:
            return None, "no-rule-match"
        if len(self.sufs[(tuple(pt[1:]), z)]) > 1:
            return None, "a:base-has-several-suffixes"
        own = _split(pt)
        if own:
            if pt[own[2]] in ABBR_ONLY:
                return None, "b:permit-has-abbreviated-suffix"
            if (own[0], z) in self.sufs:
                return None, "b:permit-reads-as-another-bcad-street"
        if len(c) != 1:
            return None, "d:several-properties"
        return next(iter(c)), None

    def link_zips(self, key, zips):
        """The rule over a source's zip set: exactly one property over all zips, and no zip may reject the key."""
        found, reasons = set(), []
        for z in zips:
            pid, why = self.link(key, z)
            if pid:
                found.add(pid)
            elif why not in ("no-rule-match", "no-number"):
                reasons.append(why)
        if len(found) == 1 and not reasons:
            return next(iter(found)), None
        return None, (reasons[0] if reasons else "d:several-properties" if found else "no-rule-match")
