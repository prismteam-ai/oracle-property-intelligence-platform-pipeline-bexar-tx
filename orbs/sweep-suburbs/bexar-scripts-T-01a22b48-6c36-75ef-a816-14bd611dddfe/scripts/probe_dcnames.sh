#!/bin/bash
# usage: probe_dcnames.sh host start end  -> prints id and final URL (slug reveals document name)
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
for i in $(seq $2 $3); do
  r=$(curl -sL -A "$UA" -r 0-0 -o /dev/null --max-time 30 -w '%{http_code} %{url_effective} %{content_type}' "https://$1/DocumentCenter/View/$i")
  echo "$i $r"; sleep 1
done
