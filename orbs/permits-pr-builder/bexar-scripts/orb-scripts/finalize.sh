#!/bin/bash
export GH_TOKEN=$(cat ~/.config/bexar/gh-token)
C=~/bexar-data/converted
exec ~/bexar-data/venv/bin/python -I ~/code/oracle-bexar-convert/bexar-convert/publish/finalize_pi.py \
  --out $C/publish/property_improvement --published $C/_work/publish/published-pi/rebuilt \
  sa-permits=$C/sa-permits/props city-permits=$C/city-permits/props > $C/publish-finalize.log 2>&1
