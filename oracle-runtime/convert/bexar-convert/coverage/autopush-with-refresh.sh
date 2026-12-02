#!/usr/bin/env bash
# Hourly county-coverage push for the Bexar conversion on this laptop (launchd agent
# ai.prismteam.county-coverage-autopush calls this instead of the generated job script).
# 1. Refresh the Oracle-runtime-shaped view ~/bexar-data/oracle-runtime-data from the conversion runner's ledger
#    (refresh_runtime_view.py: symlinks only; validated BCAD County records only; job full-20261126).
# 2. Run the job install-autopush.sh generated, unchanged (export_local_inputs.py --push).
# If the refresh fails, the push still runs on the previous view (its counts are never ahead of the ledger).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "== $(date '+%F %T') refresh view"
/usr/bin/nice -n 15 /usr/bin/python3 -I "$HERE/refresh_runtime_view.py" || echo "view refresh failed (exit $?); pushing the previous view"
exec /bin/bash "$HOME/code/prismteam/county-coverage-autopush.sh"
