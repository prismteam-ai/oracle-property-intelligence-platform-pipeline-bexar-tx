#!/bin/bash
# second pass: corrected Bexar city domains
out=/tmp/bexar/wb3
while ! grep -q DONE $out/run.log; do sleep 30; done
for d in elmendorf-tx.com cityofchinagrove.org cityofsandyoaks.com universalcitytexas.gov windcresttx.gov kirbytx.org greyforest-tx.gov somersettx.gov sthedwig.org shavanoparktx.gov; do
  [ -s $out/$d.txt ] && continue
  for t in 1 2 3; do curl -sS -m 120 "https://web.archive.org/cdx/search/cdx?url=$d/*&collapse=urlkey&fl=timestamp,original,statuscode,mimetype&limit=100000" -o $out/$d.tmp && break; sleep 20; done
  mv $out/$d.tmp $out/$d.txt 2>/dev/null; echo "$d $(wc -l < $out/$d.txt 2>/dev/null)"; sleep 5
done
echo DONE2
