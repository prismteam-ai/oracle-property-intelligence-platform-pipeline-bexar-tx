#!/bin/bash
# ocrall.sh : OCR every downloaded packet at 100dpi and list pages with building reports
S=/home/user/workspace/repo/.amp/in/orb-backup; export OMP_THREAD_LIMIT=1
cd /tmp/gaps/bh
for f in pdf/*.pdf; do
  o=${f%.pdf}.ocr.txt; [ -s "$o" ] && continue
  head -c 4 "$f" | grep -q '%PDF' || continue
  $S/pdfenv/bin/python -I $S/gaps/bh/ocrscan.py "$f" "$o" 100 >/dev/null 2>&1
  echo "$f $(grep -c '=== page' $o) $(grep -iE 'BUILDING DEPARTMENT|INSPECTION DATE|PERMITS? ISSUED|COMMUNITY DEVELOPMENT MONTHLY' $o | head -3 | tr '\n' '|')"
done
echo OCRDONE
