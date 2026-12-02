#!/bin/bash
O=~/bexar-data/converted4; D=/home/user/workspace/.amp/in/orb-backup/drive.py
if [ ! -f $O/part3-convert.exit ]; then
  cd /tmp
  BEXAR_CONVERT_OUT=$O ~/bexar-data/venv/bin/python -I $D buildsa-permits --prepared $O/_work/buildsa-2a/prepared --workers 16 --batch 50 > $O/convert-buildsa.log 2>&1; echo "buildsa $?" > $O/part3-convert.status
  BEXAR_CONVERT_OUT=$O ~/bexar-data/venv/bin/python -I $D sa-permits --prepared $O/_work/sa-part3/prepared --workers 16 --batch 50 > $O/convert-sa.log 2>&1; echo "sa $?" >> $O/part3-convert.status
  echo done > $O/part3-convert.exit
fi
exec sleep infinity
