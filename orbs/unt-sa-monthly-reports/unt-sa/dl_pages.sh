#!/bin/bash
# fetch page images listed in pages_todo.tsv (one worker, fetch.py paces 3.2 s)
cd "$(dirname "$0")"
cut -f2,3 pages_todo.tsv | while read ark seq; do echo "https://texashistory.unt.edu/iiif/ark:/67531/$ark/m1/$seq/full/max/0/default.jpg"; done | xargs -n 20 python3 -I fetch.py > /tmp/dl_pages.log 2>&1
echo done >> /tmp/dl_pages.log
