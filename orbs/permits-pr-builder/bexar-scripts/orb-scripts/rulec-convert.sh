#!/bin/bash
O=~/bexar-data/converted3
if [ ! -f $O/rulec-convert.exit ]; then
  cd /tmp && BEXAR_CONVERT_OUT=$O ~/bexar-data/venv/bin/python -I /home/user/workspace/.amp/in/orb-backup/drive.py sa-permits \
    --prepared $O/_work/sa-rulec/prepared --workers 16 --batch 50 > $O/rulec-convert.log 2>&1
  echo "exit $?" > $O/rulec-convert.exit
fi
exec sleep infinity
