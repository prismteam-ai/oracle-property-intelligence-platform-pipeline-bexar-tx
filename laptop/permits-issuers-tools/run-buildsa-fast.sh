#!/bin/zsh
# BuildSA, faster plan (Utku 2026-11-27): Building in month windows from 2022-12 (Oracle checked a month export
# equals its day/week exports), pre-2020 in 5-year windows. 1 worker, 60 s gap, stops on any refusal.
cd ~/bexar-data/permits-issuers-tools
O=/Users/utkuozdil/bexar-data/permits-issuers/san-antonio-buildsa/current
P=/Users/utkuozdil/bexar-data/permits-issuers/san-antonio-buildsa/pre2020; mkdir -p $P
R="--workers 1 --gap-ms 60000 --cool-ms 300000"
step() { node aca-run.mjs "$@" >> $OUTF 2>&1; grep -q '"stopped_on_refusal":true' <(tail -1 $OUTF) && { echo "stopped on refusal" >> $OUTF; exit 3; } }
OUTF=$O/runner.out
step --out $O --modules Building --from 2022-11 --from-day 15 --to 2022-11 --unit week --slow-s 45 $=R
step --out $O --modules Building --from 2022-12 --to 2026-11 --unit month --slow-s 240 $=R
step --out $O --modules PublicWorks,Fire,LandDevelopment --from 2022-06 --to 2026-11 --unit month --slow-s 240 $=R
OUTF=$P/runner.out
step --out $P --modules Building,Fire,LandDevelopment,PublicWorks --from 1980-01 --to 2020-10 --unit year --span-years 5 --slow-s 240 $=R
echo "ALL DONE $(date -u +%FT%TZ)" >> $O/runner.out
