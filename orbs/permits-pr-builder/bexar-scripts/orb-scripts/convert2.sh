#!/bin/bash
export BEXAR_CONVERT_OUT=~/bexar-data/converted2
~/bexar-data/venv/bin/python -I /home/user/workspace/.amp/in/orb-backup/drive.py sa-permits --workers 24 --batch 50 > ~/bexar-data/converted2/drive-sa-permits.log 2>&1
echo "exit $?" > ~/bexar-data/converted2/drive.done
exec sleep infinity
