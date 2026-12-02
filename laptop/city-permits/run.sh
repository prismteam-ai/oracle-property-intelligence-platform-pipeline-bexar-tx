#!/bin/bash
# Bexar city permits full capture. Resumable: rerun this script.
# Static sources and SmartGov listing on the direct VPN tunnel; SmartGov detail pages split across
# 3 exits (operator-approved 2026-11-26): direct tunnel + Mullvad SOCKS5 us-dal-wg-socks5-601 and -003.
cd "$(dirname "$0")"
unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
export PLAYWRIGHT_DIR=/Users/utkuozdil/code/enact-app-repos
# SmartGov throttled 4 unpaced browsers with HTTP 405 (2026-11-26 12:37 UTC): pace the details
export SG_GAP_MS=3000
export HS=/Users/utkuozdil/Library/Caches/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-mac-arm64/chrome-headless-shell
python3 -I /Users/utkuozdil/code/oracle-bexar/skills/use-oracle/runtime/counties/bexar/city-permits/capture/full_capture.py --root /Users/utkuozdil/bexar-data/city-permits --workers 4 --detail-workers 2 --exits direct,us-dal-wg-socks5-601,us-dal-wg-socks5-003
echo "capture exit $?"
