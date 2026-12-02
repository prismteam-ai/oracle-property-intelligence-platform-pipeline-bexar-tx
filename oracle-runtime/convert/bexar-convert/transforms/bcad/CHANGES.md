# Changes against the BCAD converter (oracle-bexar-bcad, read-only copy in ../../vendor/bcad/)

- `data_extractor.js` `personFrom`: name tokens containing `/` (ownership designations such as
  `L/E` life estate and `C/S`) are dropped from the given names after the first name, so they
  no longer land in `person.middle_name`. Reason: the live lexicon's `middle_name` pattern
  `^[A-Z][a-zA-Z\s\-',.]*$` rejects `/`; with the original converter about 2 % of accounts failed
  validation (benchmark, 600 accounts: 13 invalid, every one a `.../middle_name` pattern error
  such as "M L/e", "G L/e", "C/s"). First and last names are untouched. Nothing else changed.

- 2026-11-26, approved by Utku: name cleanup in `data_extractor.js`. In the full run, 17 accounts
  failed validation on `person.middle_name` (lexicon pattern `^[A-Z][a-zA-Z\s\-',.]*$`) because of
  notes in parentheses and a control character in BCAD owner and grantee names.
  - `personText(part)`: for each party (the text between `&`) before it is split into name tokens:
    control characters (U+0000–U+001F, U+007F–U+009F) become spaces; `(...)` notes are removed
    (nested too); an unclosed `(` and everything after it in that party is removed; a stray `)`
    is removed; spaces are collapsed. It is used for person parsing only. The company check runs
    on the whole text first, and a party kept as a company keeps its text unchanged. First, middle
    and last names share this path.
  - `personFrom`: a middle name that is empty or still fails the lexicon pattern is set to null
    (with a warning). The person is never dropped. First and last names were already checked
    against the lexicon pattern; a party that fails it is kept as a company, as before.
  - Results for the 17 values: `(non-Den) Temple` → `Temple`, `(s Carl Friedsa` → null,
    `Jane (nee Gutierrez)` → `Jane`, `Roger G (son)` → `Roger G`, `Alexandra (minor)` → `Alexandra`,
    `(eddie)` → null, `A (rudy)` → `A`, `J (minor)` → `J`, `(hope) O` → `O`, `H (decd)` → `H`,
    `(lopez)` → null (twice), `\x02 Rom` → `Rom`, `Irene (minor)` → `Irene`, `(gutierrez)` → null,
    `Serenity (minor)` → `Serenity`, `C (decd)` → `C`. In 123936, 124082 and 135265 the same person
    had been written twice, with and without the note; it is now written once, with the same links.
  - Tests: `data_extractor.test.js` (a copy of the vendored test, its fixture copied read-only to
    `../../fixtures/bexar-bcad-replay`) gets a test with the 17 raw BCAD strings, pinned in
    `name-cleanup-cases.json`. `node --test data_extractor.test.js`: 6/6 pass.
  - Unchanged elsewhere: 400 random accounts already converted give byte-identical output. Of
    32,190 converted accounts, 2 already-valid ones would change if converted again (not re-queued):
    123409 `CANAS, (HERNANDEZ) YOLANDA` becomes the person Yolanda Canas instead of a company; and
    102933 `VISTA VERDE PLAZA,JV(LARRY G` becomes a person (first name "Jv"), a regression ("JV" is not
    in the company-word list).
  - Other pattern fields this converter writes (`first_name`, `last_name`, address `city_name`,
    `state_code`, `postal_code`, `plus_four_postal_code`, the year fields) were already guarded by
    their patterns.

- 2026-11-26, approved by Utku: company words. `COMPANY` gets 13 whole-word entity abbreviations,
  each found only in organization names in the captured BCAD owner and grantee names (643,527
  scanned); example accounts in brackets:
  `JV` [102933 VISTA VERDE PLAZA,JV(LARRY G; 102541 K & N JV], `PC` [102938 ESTES & GANDHI PC],
  `PTSHP` [102535 TIOA MASTERS LIMITED PTSHP], `LLLP` [209996 COUNTRY OAKS MHC LLLP],
  `LLLC` [115036 HOLD OR FLIP LLLC], `FSB` [105387 WACHOVIA MORTGAGE FSB],
  `TRST` [121575 WOODLAWN TRST], `TRSTE` [152538 HEINZ JANICE M TRSTE], `MGMT` [110731 WILDWOOD MGMT],
  `SVCS` [106085 NGHBRHD HOUSING SVCS OF SA], `CTR` [131798 GUADALUPE CULTURAL ARTS CTR],
  `INTL` [112974 SAN ANTONIO INTL HOTELS], `CHRCH` [142145 CAMINO DEL REY BAPTIST CHRCH].
  - Already present: LTD, LP, LLP, PLLC, TR, EST. `ETAL` is not a company word; it is stripped as
    a suffix ("ET AL").
  - Not added: `LC` (initials in "GRAHAM LC MAURICE III", "JORDAN JASON PAUL & SHANNON LC"); `PA` (a
    person in "FRAUSTO, JUAN JR & PA"); `NA` and `DEV` (can be name parts); `DBA` (a person doing
    business as).
  - 102933 `VISTA VERDE PLAZA,JV(LARRY G` is a company again (its stored output was already a company).
  - Test `company words: ...` in `data_extractor.test.js` (102933; 123409 stays the person Yolanda
    Canas; one example per added word; LC and PA stay people). `node --test`: 7/7 pass.
  - Unchanged elsewhere: 400 random converted accounts are byte-identical. Of 64,183 converted
    accounts, 130 would change; the list is in `company-words-changed.json`. All but one turn a
    mis-parsed organization "person" (e.g. "Masters Limited Ptshp Tioa", "Jv N") into a company. The
    exception is 123434 `NASSER NAKISSA FAMILY TRST & GREER THERESA`: the whole string becomes one
    company, so Theresa Greer is no longer written as a person (before, she was wrongly "Greer
    Theresa Nasser"). That is not a clear improvement, so it is not requeued. The other 129, plus
    102933 and 123409, are in `~/bexar-data/converted/bcad/requeue.pending.txt` (131).
