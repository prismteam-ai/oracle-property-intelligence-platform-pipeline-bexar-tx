#!/bin/bash
# BuildSA hole 2022-10-22..2022-11-07, Building, laptop pacing (1 worker, 60 s gap, 45 s slow / 300 s cool).
export HS=/home/user/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell
O=/home/user/workspace/buildsa/current
cd "$(dirname "$0")"
node aca-run.mjs --out $O --modules Building --from 2022-10 --to 2022-11 --unit week --workers 1 --gap-ms 60000 --slow-s 45 --cool-ms 300000 >> $O/runner.out 2>&1
echo "HOLE DONE $(date -u +%FT%TZ)" >> $O/runner.out
