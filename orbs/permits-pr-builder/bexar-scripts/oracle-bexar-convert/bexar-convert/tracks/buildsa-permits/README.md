# buildsa-permits track (City of San Antonio BuildSA, Accela Citizen Access)

San Antonio's current permit system, BuildSA (`aca-prod.accela.com/COSA`). It is captured as
general-search exports, one CSV per module and date window (Building, Fire, LandDevelopment,
PublicWorks), by `tools/aca-run.mjs`, and each CSV has its own `.receipt.json`. The published
open-data records of TX/bexar/property_improvement come from the City's own extract of this system
(building and trade permits). This track adds BuildSA records that extract does not have, in the same
record shape.

## Commands

```bash
T=~/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits
BEXAR_ATLAS_DIR=<county tables> BEXAR_SEEDS=<seeds.jsonl> BEXAR_SITUS_TSV=<situs.tsv> \
BEXAR_PUBLISHED_PI_DIR=<group appended to> \
  ~/bexar-data/venv/bin/python3 -I $T/build <capture-part> <work-dir>   # one JSON summary line
$T/convert_one <work-dir>/prepared/<prop_id>.zip <props>/<prop_id>      # exit 0, or 1 + one stderr line
```

- `<capture-part>`: window CSVs `<Module>_<start>_<end>.csv` and their receipts, in `buildsa-raw/` or
  at the top level. `state.json` is optional; only its failed windows that never completed are reported.
  A window is read only when its CSV sha256 and row count equal its receipt.
- `BEXAR_ATLAS_DIR`: `county_address`, `county_address_has_parcel`, `county_parcel`, `county_property`
  `.parquet` of the County group on main. `BEXAR_SEEDS`: the seeds built from the same tables
  (`build_seeds.py`, every record CID-checked). Without `BEXAR_SITUS_TSV` the situs index is regenerated
  (`common/atlas_index.py`).
- `BEXAR_PUBLISHED_PI_DIR`: `property_improvement.parquet` + `parcel.parquet` of the group the result is
  appended to. Its numbers decide the dedupe (below).
- `BEXAR_BUILDSA_LINKS_FILE` (optional): `{ap_number, bcad_prop_id, rule}` JSONL(.gz), as sa-permits'
  `BEXAR_SA_LINKS_FILE`. When set, only listed records are linked, each to its listed property, and the
  address rules are not used; scope and the dedupe against `BEXAR_PUBLISHED_PI_DIR` still apply.
- `convert_one`: `elephant-cli transform --offline` with `transform/handler.js` (data group
  "Property Improvement"), then the vendored `sa-permits/scripts/add-seed.py` and `common/permit_rid.py`,
  as `sa-permits/convert_one` does. The runner (or `drive.py`) validates each batch online.

## Rules

- **Dedupe within a part:** one row per Record Number, first window in (module, start, end) order. A
  record that is in both a week window and its month window is read once.
- **Scope:**
  - Record Types in `handler.js` `RECORD_TYPE` (the build reads its keys). Types with published
    open-data records use those records' (improvement_type, improvement_action). Fire systems
    (FireProtectionSystem), Tree Permit (VegetationRemoval), Sidewalk-Curb and Commercial Street
    Improvement (RightOfWayPermit), and Billboard Demolition are added.
  - Out of scope: certificates of occupancy, signs, garage sales, short-term rentals, banners,
    operating and occupancy licences, registrations, plan reviews and studies.
  - Also dropped: TMP records, converted Hansen masters (`<seq>-<A/P#>`, already in sa-permits), and
    statuses of permits that were never issued (`NOT_ISSUED`: Withdrawn, Under Review, Fees Due, ...).
- **Fields:**
  - The export Date becomes `permit_issue_date`, except for status COO Issued, where Date is the
    filing date.
  - `improvement_status`, `completion_date` and `contractor_type` are null and `permit_required` is
    true, as in the published records.
  - `source_http_request` is the window's search postback: POST to `CapHome.aspx`, with
    module/TabName in `multiValueQueryString` and the window dates in the form body.
- **Linking:** the Address (`<street> [unit] <city>, TX <zip>`; state, zip and city optional) becomes a
  street key and zip. It is then matched with the sa-permits rules in `../sa-permits/lib/situs_link.py`:
  raw, then USPS-normalized, then the bare street key with a zip. The Fire and LandDevelopment exports
  have no Address column, so their records are reported as `no_address_in_export`.
- **Dedupe against `BEXAR_PUBLISHED_PI_DIR`:**
  - A BuildSA record of an earlier part (source `aca-prod.accela.com`) is dropped by number, wherever it is.
  - Any other permit is dropped when its number is already published on the same property, or on
    another property (no second copy).

## Parts (a series appended to one pending build)

Each new capture part is built into its own work dir. Its `BEXAR_PUBLISHED_PI_DIR` is the tables of the
pending build (`<finalize out>/tables/{property_improvement,parcel}`), so numbers already in earlier parts
are dropped. Its props are then passed to `finalize_pi.py` together with the earlier parts. The merge base
stays the live Atlas group (`publish/published_from_group.py` on that group's directory).
