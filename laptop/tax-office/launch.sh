#!/bin/bash
# Resumable launch of the Tax Office capture. Usage: launch.sh <run-id> <direct-workers> <proxy-workers> <exit>... [-- <spare>...]
# Exits/spares as name=relay (relay = Mullvad socks name without domain), or "direct".
S=/Users/utkuozdil/code/oracle-bexar-tax-office/skills/use-oracle/runtime/counties/bexar/tax-office/scripts/full_capture.py
O=/Users/utkuozdil/bexar-data/tax-office
run=$1; dw=$2; pw=$3; shift 3
args=(); mode=exit
for x in "$@"; do
  if [ "$x" = "--" ]; then mode=spare; continue; fi
  if [ "$x" = direct ]; then args+=(--exit direct); continue; fi
  args+=(--$mode "${x%%=*}=${x#*=}.relays.mullvad.net:1080")
done
cd "$O" && nohup python3 -I "$S" --accounts /Users/utkuozdil/bexar-data/bcad/account-list --out "$O" \
  --workers "$dw" --proxy-workers "$pw" --run-id "$run" "${args[@]}" > "$O/$run.out" 2>&1 < /dev/null & disown
echo "launched $run"
