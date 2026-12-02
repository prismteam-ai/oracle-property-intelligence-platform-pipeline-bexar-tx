#!/bin/bash
O=~/bexar-data/converted6; D=/home/user/workspace/.amp/in/orb-backup/drive.py
if [ ! -f $O/p5-bsa.exit ]; then
  cd /tmp
  BEXAR_CONVERT_OUT=$O ~/bexar-data/venv/bin/python -I $D buildsa-permits --prepared $O/_work/buildsa-p5/prepared --workers 8 --batch 20 > $O/convert-bsa.log 2>&1; echo "bsa $?" > $O/p5-bsa.exit
fi
exec sleep infinity
