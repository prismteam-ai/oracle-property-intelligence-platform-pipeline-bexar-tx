# COSA Permits_Issued (AGOL) -> still-unlinked BuildSA, tag cosa_permits_issued_xy

- Pull: builder's agol_pages.tgz (72 OBJECTID pages, 143,735 rows, receipts.jsonl, all sha256 verified). Live count 2026-12-01T06:25:07Z: 143,735 (count.json, HTTP 200, sha256 bb496e2d...).
- Join: 1,481 of 31,964 still-unlinked BuildSA permits are in Permits_Issued (999 distinct X/Y).
- Point-in-parcel: maps.bexar.org Parcels/MapServer/0, one query per distinct point, PropID+Situs only, ~0.3 s pacing; receipts in pip_receipts.jsonl (2,892 points; 405 seeded from the builder's pip_partial).
- Rule (classA.py): every point in exactly one parcel, all the same parcel, PropID active in county7; BuildSA printed key and every AGOL address = County situs on house number + street (addr_norm; zip may differ; omitted directional allowed).
- Unlinked result: 1 link (SDW-CRB-PMT25-38500100 -> 1445030), 0 first-permit properties vs #236 (1445030 already in #236).
  Funnel: 1,307 parcel not in county7 (active check), 151 point not in exactly one parcel, 22 BuildSA address disagrees, 1 linked.
- Holdout: #236 BuildSA (source_host aca-prod.accela.com) in AGOL: 2,236 permits; rule links 1,150 (1,055 properties), 1,150 agree with the published parcel = 100.00%.
  (No BuildSA printed key available for holdout rows, so the AGOL address alone carries the address check.) 956 rejected on address, mostly an omitted/different street suffix.
- Hand check of the new link: live parcel 1445030 polygon contains the point (handcheck_1445030.json), situs 1707 W MALLY BLVD, legal "NCB 11071 (1707 W MALLEY SUBD) BLK 1 LOT 25"; permit not in #236. Pass.
- Informational, not staged (alt_outside_county7.txt): if parcels absent from county7 were allowed and matched to live BCAD situs, 621 permits / 402 properties would pass class A.
