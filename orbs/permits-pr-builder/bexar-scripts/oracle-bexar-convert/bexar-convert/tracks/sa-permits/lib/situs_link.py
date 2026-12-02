"""BCAD situs linking for San Antonio permits (the sa-permits link rules, shared with buildsa-permits).

Situs TSV lines (common/atlas_index.write_situs_tsv): street key, zip, BCAD prop_id, property_cid.

Rules in order; a rule runs only when the earlier ones found no candidate, so an ambiguous match is
never resolved by a looser rule (see CHANGES.md, 2026-11-27):
  1. street+zip, or street-unique-no-zip for a row without a zip, on the raw street key
  2. the same two rules on USPS Pub 28 normalized keys (addr_norm.norm)      match "norm"
  3. bare street key (addr_norm.bare) + zip, exactly one property in the zip  match "norm+bare"
A row without a street number links only when rule 1 gives exactly one candidate.
"""
import collections

import addr_norm

MATCH_RULES = ("raw", "norm", "norm+bare")


class SitusIndex:
    def __init__(self, situs_tsv, match="norm+bare"):
        assert match in MATCH_RULES, match
        self.match = match
        self.situs = collections.defaultdict(list)
        self.by_key = collections.defaultdict(set)
        self.n_situs, self.n_key, self.n_bare = (collections.defaultdict(set) for _ in range(3))
        for line in open(situs_tsv):
            k, z, pid, _pc = line.rstrip('\n').split('\t')
            self.situs[(k, z)].append(pid)
            self.by_key[k].add(pid)
            if match != "raw":
                nk = addr_norm.norm(k)
                self.n_situs[(nk, z)].add(pid)
                self.n_key[nk].add(pid)
                if match == "norm+bare":
                    self.n_bare[(addr_norm.bare(k), z)].add(pid)

    def link(self, key, z, has_number):
        """-> (candidates, basis, reason). Linked when len(candidates) == 1 and reason is None."""
        cands = self.situs.get((key, z), []) if z else sorted(self.by_key.get(key, []))
        basis = 'street+zip' if z else 'street-unique-no-zip'
        reason = None
        if not has_number:
            if len(cands) != 1:
                reason = 'ambiguous' if cands else 'no-street-number'
        elif not cands and self.match != 'raw':
            nk = addr_norm.norm(key)
            cands = sorted(self.n_situs.get((nk, z), ())) if z else sorted(self.n_key.get(nk, ()))
            basis = 'normalized:street+zip' if z else 'normalized:street-unique-no-zip'
            if len(cands) > 1:
                reason = 'ambiguous-normalized'
            elif not cands and z and self.match == 'norm+bare':
                cands = sorted(self.n_bare.get((addr_norm.bare(key), z), ()))
                basis = 'bare-street+zip'
                if len(cands) > 1:
                    reason = 'ambiguous-bare'
        if not (len(cands) == 1 and reason is None):
            reason = reason or ('ambiguous' if cands else 'unmatched')
        return cands, basis, reason
