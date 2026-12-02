#!/bin/bash
O=~/bexar-data/converted5; D=/home/user/workspace/.amp/in/orb-backup/drive.py
if [ ! -f $O/part4-convert.exit ]; then
  cd /tmp
  BEXAR_CONVERT_OUT=$O ~/bexar-data/venv/bin/python -I $D staged-sources --prepared $O/_work/staged-4/prepared --workers 16 --batch 50 > $O/convert-staged.log 2>&1; echo "staged $?" > $O/part4-convert.status
  BEXAR_CONVERT_OUT=$O ~/bexar-data/venv/bin/python -I $D buildsa-permits --prepared $O/_work/buildsa-4/prepared --workers 16 --batch 50 > $O/convert-buildsa.log 2>&1; echo "buildsa $?" >> $O/part4-convert.status
  echo done > $O/part4-convert.exit
fi
exec sleep infinity
