#!/bin/bash
export GH_TOKEN=$(cat ~/.config/bexar/gh-token)
C=~/bexar-data/converted; C2=~/bexar-data/converted2
if [ ! -f $C2/finalize.exit ]; then
  ~/bexar-data/venv/bin/python -I ~/code/oracle-bexar-convert/bexar-convert/publish/finalize_pi.py \
    --out $C2/publish/property_improvement --published $C/_work/publish/published-pi/rebuilt \
    sa-permits=$C2/sa-permits/props city-permits=$C/city-permits/props > $C2/publish-finalize.log 2>&1
  echo "exit $?" > $C2/finalize.exit
fi
exec sleep infinity
