#!/bin/zsh
# BuildSA current system: Building in week windows from 2022-05, other modules monthly from 2022-06. Stops on refusal.
cd ~/bexar-data/permits-issuers-tools
O=/Users/utkuozdil/bexar-data/permits-issuers/san-antonio-buildsa/current
node aca-run.mjs --out $O --modules Building --from 2022-05 --to 2026-11 --unit week --workers 1 --gap-ms 60000 --slow-s 45 --cool-ms 300000 >> $O/runner.out 2>&1
grep -q '"stopped_on_refusal":true' <(tail -1 $O/runner.out) && exit 3
node aca-run.mjs --out $O --modules PublicWorks,Fire,LandDevelopment --from 2022-06 --to 2026-11 --unit month --workers 1 --gap-ms 60000 --slow-s 45 --cool-ms 300000 >> $O/runner.out 2>&1
grep -q '"stopped_on_refusal":true' <(tail -1 $O/runner.out) && exit 3
P=~/bexar-data/permits-issuers/san-antonio-buildsa/pre2020; mkdir -p $P
node aca-run.mjs --out $P --modules Building,Fire,LandDevelopment,PublicWorks --from 1980-01 --to 2020-10 --unit year --workers 1 --gap-ms 60000 --slow-s 45 --cool-ms 300000 > $P/runner.out 2>&1
