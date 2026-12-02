#!/bin/bash
O=~/bexar-data/converted6; D=/home/user/workspace/.amp/in/orb-backup/drive.py
if [ ! -f $O/p5-staged.exit ]; then
  cd /tmp
  BEXAR_CONVERT_OUT=$O ~/bexar-data/venv/bin/python -I $D staged-sources --prepared $O/_work/staged-5/prepared --workers 12 --batch 50 > $O/convert-staged.log 2>&1; echo "staged $?" > $O/p5-staged.exit
fi
exec sleep infinity
