#!/bin/bash
# OCR the image-only Balcones Heights packets (no text layer, no embedded files) so their permit pages can be found.
# usage: bh_ocr.sh <raw/bh dir> <packet basename>...   -> <dir>/ocr/<packet>/p-NNN.txt
set -e; export OMP_THREAD_LIMIT=1
R=$1; shift
for b in "$@"; do
  o=$R/ocr/$b; mkdir -p $o
  [ -f $o/done ] && continue
  ls $o/p-*.png >/dev/null 2>&1 || pdftoppm -r 200 -gray -png "$R/packets/$b.pdf" $o/p
  ls $o/p-*.png | while read f; do [ -s "${f%.png}.txt" ] && rm "$f" || echo "$f"; done | xargs -P 14 -I{} sh -c 'tesseract "{}" "${1%.png}" -c preserve_interword_spaces=1 --psm 6 >/dev/null 2>&1 && rm "{}"' _ {}
  touch $o/done; echo "ocr $b $(ls $o/*.txt | wc -l) pages"
done
