# staged-sources track (staged first-permit sources for Bexar permits part 4)

One track for small sources that other threads staged as link sets: TDHCA manufactured-home
installations and TWDB water-well reports (both **secondary state sources**), San Antonio
Demo_Permits and ROW Permitting layers, Olmos Park, Balcones Heights and China Grove council-packet
permit lists, and Universal City SmartGov parcel pages. Each source has a loader in
[`lib/sources.py`](./lib/sources.py) that turns it into one record shape; one handler
([`transform/handler.js`](./transform/handler.js)) maps that shape to `property_improvement`.

## Commands

```bash
T=~/code/oracle-bexar-convert/bexar-convert/tracks/staged-sources
BEXAR_ATLAS_DIR=<county tables> BEXAR_SEEDS=<seeds.jsonl> BEXAR_SITUS_TSV=<situs.tsv> \
BEXAR_PUBLISHED_PI_DIR=<group appended to> \
  ~/bexar-data/venv/bin/python3 -I $T/build <sources.json> <work-dir>   # one JSON summary line
$T/convert_one <work-dir>/prepared/<prop_id>.zip <props>/<prop_id>      # exit 0, or 1 + one stderr line
```

`<sources.json>` maps each loader name (`tdhca`, `twdb`, `sa-demolition`, `sa-row`, `olmos-park`,
`balcones-heights`, `china-grove`, `universal-city`) to its staged files; a source not named is
skipped. `convert_one` is `city-permits/convert_one` with this track's handler and
`lib/set_rid.py` in place of `common/permit_rid.py`.

## Rules

- **Receipts:** a page, packet or yearly ZIP is read only when its sha256 equals its receipt (and,
  where the receipt has one, its HTTP status is 200).
- **Linking:** TDHCA and Olmos Park link by address with [`lib/linker.py`](./lib/linker.py) (the
  sa-permits rules, then situs rows that print the city instead of a zip; units, lots and spaces
  removed; exactly one property or unlinked). The other sources carry the sender's BCAD link
  (TWDB: point inside exactly one parcel, at least 5 m from its edge; ROW: address and/or point;
  BH, CG: house number + street within the city's zips; UC: parcel page whose situs has one BCAD
  account). A BCAD account without a published County record is skipped.
- **Scope:** TWDB drops Injection and Test Well. Balcones Heights drops the sender's
  non-construction rows, rows with no printed category and rental registrations (RPRIP). China
  Grove drops food licences, business registrations, temporary signs and plat recordings.
  Universal City drops temporary-use permits and the multi-BCAD situs rule.
- **Dedupe:** a numbered record is dropped when its number is already published on the same
  property; a San Antonio record also when its number is published on any property.
- **Fields:** nothing is inferred. `permit_number` is the jurisdiction's own number, or absent
  (TDHCA, TWDB, China Grove print none); `request_identifier` is that number or the source key.
  Types and actions come only from printed text (Olmos Park: one trade only when every fee name
  that states a trade states the same one). Dates only as printed: TDHCA install date and TWDB
  drilling end date as `completion_date`, Olmos Park only a printed Issued Date. `permit_required`
  is not written for the two state sources.
- **No PII:** names, phones, e-mail addresses and driller/installer/contractor text are not copied;
  no contractor is written.
