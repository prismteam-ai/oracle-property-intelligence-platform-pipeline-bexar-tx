#!/bin/bash
# OCR each page of a PDF at 150 dpi into <pdf>.ocr/NNN.txt. Usage: kirby-ocr.sh file.pdf
f=$1; d=$f.ocr; mkdir -p $d; n=$(pdfinfo "$f" | awk '/^Pages/{print $2}')
for i in $(seq 1 $n); do o=$d/$(printf %03d $i); [ -s $o.txt ] && continue
  pdftoppm -r 150 -gray -f $i -l $i -png "$f" $o >/dev/null 2>&1; tesseract $o*.png $o -l eng quiet >/dev/null 2>&1; rm -f $o*.png; done
echo done $f
