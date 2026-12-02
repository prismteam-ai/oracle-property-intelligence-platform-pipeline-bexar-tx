#!/bin/bash
# Wayback CDX scan of Bexar city sites for permit-like documents; one request at a time.
out=/tmp/bexar/wb3
for d in alamoheightstx.gov alamoheights.org balconesheightstx.gov balconesheights.org cityofcastlehills.com castlehills-tx.gov chinagrovetx.gov conversetx.net conversetx.gov elmendorftx.gov cityofelmendorf.com fairoaksranchtx.org greyforest-tx.gov cityofgreyforest.com helotes-tx.gov hcv.org hollywoodpark-tx.gov kirbytx.org leonvalleytexas.gov liveoaktx.net lytletx.org olmospark.org stedwigtx.gov sthedwig.org sandyoakstx.org schertz.com ci.selma.tx.us shavanopark.org shavanoparktx.gov somersettx.gov terrell-hills.com terrellhills.com universalcitytexas.com uctx.gov vonormytx.gov windcrest-tx.gov ci.windcrest.tx.us cibolotx.gov ci.garden-ridge.tx.us; do
  [ -s $out/$d.txt ] && continue
  for t in 1 2 3; do
    curl -sS -m 120 "https://web.archive.org/cdx/search/cdx?url=$d/*&collapse=urlkey&fl=timestamp,original,statuscode,mimetype&limit=100000" -o $out/$d.tmp && break
    sleep 20
  done
  mv $out/$d.tmp $out/$d.txt 2>/dev/null
  echo "$d $(wc -l < $out/$d.txt 2>/dev/null)"
  sleep 5
done
echo DONE
