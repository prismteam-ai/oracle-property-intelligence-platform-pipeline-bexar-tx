#!/bin/bash
# Wait for the converse-backfill harvest (log ends DONE or BLOCK), then stage it and rerun the gap sweep.
set -e
until amp orb service logs converse-backfill 2>&1 | tail -3 | grep -qE "]: (DONE|BLOCK)"; do sleep 30; done
amp orb service logs converse-backfill 2>&1 | grep -E "]: (DONE|BLOCK)" | tail -1
amp orb service logs converse-backfill 2>&1 | grep -q "]: BLOCK" && exit 3
amp orb service stop converse-backfill || true
echo "days $(wc -l < ~/bexar-in/next/converse/backfill/days-done.txt)"
bash ~/workspace/.amp/in/orb-backup/converse_gap.sh
cd /tmp && ~/bexar-data/venv/bin/python -I ~/workspace/.amp/in/orb-backup/cross_method_sweep_gaps.py ~/bexar-in/next/xmethod-gaps
