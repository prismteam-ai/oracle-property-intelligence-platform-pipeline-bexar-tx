#!/bin/bash
# San Antonio Legacy full export capture (exports only) + dedupe. Browser via the exit below; no other proxy.
# Resumable: rerun this script; done windows are skipped (state.json).
cd "$(dirname "$0")"
unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
# 2026-11-26 15:45 UTC: browser sessions throttled on the direct tunnel (start-page timeouts, 318 s
# vs 100 s for the same export through the exit). Operator failover approval: Mullvad SOCKS5 exit.
export LPDP_EXIT=us-phx-wg-socks5-201
export LPDP_EXIT_IP=23.234.88.20
export LPDP_PROXY=socks5://us-phx-wg-socks5-201.relays.mullvad.net:1080
export PROFILE_MJS=/Users/utkuozdil/bexar-data/sa-permits/lib/profile.mjs
python3 -I /Users/utkuozdil/code/oracle-bexar/skills/use-oracle/runtime/counties/bexar/sa-permits/scripts/full_capture.py --root /Users/utkuozdil/bexar-data/sa-permits --workers 4 --start 1998-01-01 --end 2021-12-31 --boundary-after 2020-11-29
echo "capture exit $?"
/Users/utkuozdil/bexar-data/permits-venv/bin/python -I /Users/utkuozdil/code/oracle-bexar/skills/use-oracle/runtime/counties/bexar/sa-permits/scripts/sa_dedupe.py --root /Users/utkuozdil/bexar-data/sa-permits --published /Users/utkuozdil/bexar-data/atlas/permits/pi_property_improvement.parquet
echo "dedupe exit $?"
