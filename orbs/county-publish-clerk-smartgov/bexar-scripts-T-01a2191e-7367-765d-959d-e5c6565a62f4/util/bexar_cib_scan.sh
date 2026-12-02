#!/bin/bash
D=/home/user/workspace/.amp/in/orb-backup; W=/tmp/cibscan; mkdir -p $W/pdf
while read u; do f=$W/pdf/$(basename "$u"); st=$(curl -s -m 90 -o "$f" -w "%{http_code} %{size_download}" "$u")
 $D/venv/bin/python -I $D/bexar_pdftxt.py "$f" > "$f.txt" 2>/dev/null
 n=$(grep -ciE 'fees collected|permit type|permit #|permit no|mgo|mygovernmentonline' "$f.txt")
 echo "$(date -u +%H:%M:%S) $st pages=$(head -1 "$f.txt"|cut -d' ' -f3) hits=$n $(basename "$u")"; rm -f "$f"
done < $D/bexar_cib_urls.txt
echo DONE
