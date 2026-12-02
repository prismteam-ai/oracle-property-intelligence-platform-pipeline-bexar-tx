#!/bin/bash
O=~/bexar-data/converted6; D=/home/user/workspace/.amp/in/orb-backup/drive.py
if [ ! -f $O/p5-sa.exit ]; then
  cd /tmp
  BEXAR_CONVERT_OUT=$O ~/bexar-data/venv/bin/python -I $D sa-permits --prepared $O/_work/sa-p5/prepared --workers 12 --batch 50 > $O/convert-sa.log 2>&1; echo "sa $?" > $O/p5-sa.exit
fi
exec sleep infinity
