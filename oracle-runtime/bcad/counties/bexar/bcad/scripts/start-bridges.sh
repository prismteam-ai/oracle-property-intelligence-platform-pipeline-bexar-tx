#!/bin/bash
# Start one local HTTP CONNECT bridge per Mullvad SOCKS5 exit (see socks_bridge.py), detached.
# Each exit is checked first through am.i.mullvad.net (DNS resolved by the proxy); an exit that
# fails or shares an address with another (or with the tunnel itself) is not started.
#   BRIDGES="18081=us-mkc-wg-socks5-001 18082=us-chi-wg-socks5-101 18083=us-txc-wg-socks5-001"
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOGS="${LOGS:-$HOME/bexar-data/bcad/bridges}"
BRIDGES="${BRIDGES:-18081=us-mkc-wg-socks5-001 18082=us-chi-wg-socks5-101 18083=us-txc-wg-socks5-001}"
mkdir -p "$LOGS"
seen="$(curl -s -m 20 https://am.i.mullvad.net/json | python3 -c 'import json,sys;print(json.load(sys.stdin)["ip"])')"
echo "tunnel exit: $seen"
for b in $BRIDGES; do
  port=${b%%=*}; relay=${b#*=}; host=$relay.relays.mullvad.net
  ip=$(curl -s -m 20 --socks5-hostname $host:1080 https://am.i.mullvad.net/json | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d["ip"] if d.get("mullvad_exit_ip") else "")' 2>/dev/null)
  if [ -z "$ip" ]; then echo "$relay: check failed, skipped"; continue; fi
  if echo " $seen " | grep -q " $ip "; then echo "$relay: exit $ip shared, skipped"; continue; fi
  seen="$seen $ip"
  pkill -f "socks_bridge.py $port " 2>/dev/null
  pid=$(python3 -I "$HERE/run_detached.py" "$LOGS/$relay.log" python3 -I "$HERE/socks_bridge.py" $port $host)
  echo "$relay: exit $ip, bridge 127.0.0.1:$port pid $pid"
done
