#!/bin/bash
cd ~/code/oracle-bexar-convert/bexar-convert
nice -n 5 python3 -I runner/convert.py run --workers 16 --batch 100 --tracks bcad
echo "EXIT $?"
exec sleep infinity
