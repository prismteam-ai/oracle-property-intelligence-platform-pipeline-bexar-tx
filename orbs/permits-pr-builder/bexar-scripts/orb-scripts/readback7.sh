#!/bin/bash
cd ~/code/atlas; O=~/bexar-data/converted6/publish/pi-pr5; D=/tmp/rb7; mkdir -p $D; S=$O/readback.txt; : > $S
node .tables-list.mjs baguqeerapkmp45nk3sbsogczx5gddn46ecug7kjed5oqgidzatpfcoqglsyq | grep -P '\t0\t' | while IFS=$'\t' read t i c n; do
  node .fetch-part.mjs $c $D/$t.parquet > $D/$t.log 2>&1 && cmp -s $D/$t.parquet $O/tables/$t/part-00000.parquet && echo "$t ok $c" >> $S || echo "$t FAIL $c" >> $S
done; echo done >> $S
exec sleep infinity
