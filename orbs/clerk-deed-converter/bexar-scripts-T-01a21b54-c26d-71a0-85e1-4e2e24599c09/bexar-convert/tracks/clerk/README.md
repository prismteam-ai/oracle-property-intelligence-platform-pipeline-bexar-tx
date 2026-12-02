# clerk track (Bexar County Clerk deeds -> County group sales_history/deed/file/person/company)

Full-scale run of the pilot converter in `../../vendor/oracle-bexar/clerk` (handler.js unchanged; its
`node --test handler.test.js` passes 8/8). Link rule, numbers and the merge rule: `bexar-sources.yaml`
`clerk` and `merge`.

```bash
L=tracks/clerk/lib
# 1. BCAD deed-history index + account-list seeds from the BCAD capture tars (zips stay in memory)
python3 -I $L/bcad_deed_index.py <tar|-> <label> parts/<label>.jsonl 12; python3 -I $L/merge_deed_index.py parts/ bcad-index/
python3 -I $L/bcad_seed_index.py <tar|-> bcad-seeds/<label>.jsonl 12
# 2. join every Clerk row to the index (instrument / volume-page only)
python3 -I $L/join.py ~/bexar-data/clerk bcad-index/bcad-deed-index.jsonl clerk-join 16
# 3. one prepared ZIP per linked property, 4. transform + Seed + validate on all cores, 5. report
python3 -I $L/build_inputs.py ~/bexar-data/clerk clerk-join bcad-index/bcad-deed-index.jsonl bcad-seeds clerk-prepared 12
tracks/clerk/run --prepared clerk-prepared --out clerk-out --workers 16
python3 -I $L/report.py ~/bexar-data/clerk clerk-join bcad-index/bcad-deed-index.jsonl clerk-out clerk-out/clerk-report.json --sample 200
```

`run` resumes from `ledger.jsonl`. It does not use `runner/convert.py` (macOS binary sha256, max 8 workers,
needs `published.sqlite`, online validate). 2026-11-27 on 16 cores: 607,601 properties in 750 s.
