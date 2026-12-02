#!/bin/bash
# Regenerate the merged #188 PI group (every record CID-checked) as the published base for BuildSA part 1.
O=/home/user/bexar-data/converted3/_work/publish/published-pi188/rebuilt
if [ ! -f $O.exit ]; then
  ~/bexar-data/venv/bin/python -I ~/code/oracle-bexar-convert/bexar-convert/publish/rebuild_published_pi.py /home/user/bexar-data/atlas/pi188flat ~/bexar-in/live/county ~/bexar-data/converted/_work/lexicon $O > $O.log 2>&1
  echo "exit $?" > $O.exit
fi
exec sleep infinity
