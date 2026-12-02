#!/bin/bash
D=/home/user/workspace/.amp/in/orb-backup; U=https://ipfs.filebase.io/ipfs/bafybeigknxjnjuwbrqgwlqvvn3psnapzkjzcggndn37vqx52sey3dm63yi
for r in 1 2; do echo "run $r start $(date -u +%FT%TZ)" >> /tmp/sc.log; npx -y node@22 $D/stream_check.mjs $U $D/car-parts-expected.json >> /tmp/sc.out 2>> /tmp/sc.log; done
echo ALLDONE >> /tmp/sc.out; sleep infinity
