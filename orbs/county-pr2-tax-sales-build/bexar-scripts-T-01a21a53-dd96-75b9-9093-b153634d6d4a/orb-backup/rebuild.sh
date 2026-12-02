#!/bin/bash
nice -n 5 python3 -I /home/user/stream/early/code/oracle-bexar-convert/bexar-convert/publish/rebuild_published_county.py build /home/user/bexar-data/converted/_work/publish/published-county /home/user/stream/early/bexar-data/converted/_work/lexicon /home/user/stream/early/bexar-data/converted/_work/publish/county/keep.json /home/user/bexar-data/converted/_work/publish/published-county/rebuilt --chunks 12
echo "EXIT $?"
exec sleep infinity
