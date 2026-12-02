#!/bin/bash
# Wait for transfer/bexar-clerk-pages.tgz, download it, check its sha256, split it into 3.9 MB parts for upload_thread_file.
set -u
S3=/home/user/workspace/.amp/in/orb-backup/s3.sh
set -a; . ~/.config/bexar/filebase.env; set +a
K=transfer/bexar-clerk-pages.tgz
WANT=2d84f9b0655c4c27ed6cd5993e3707d459e37b04cdfb8b5e18d23f1c0ee3f00d
D=/home/user/workspace/.amp/tmp-clerk-pages; mkdir -p $D; cd $D
log(){ echo "$(date -u +%H:%M:%SZ) $*"; }
until $S3 s3api head-object --bucket "$FILEBASE_BUCKET" --key $K >/dev/null 2>&1; do sleep 120; done
log "object present"
for i in 1 2 3; do
  $S3 s3 cp --only-show-errors s3://$FILEBASE_BUCKET/$K bexar-clerk-pages.tgz && break
  log "download attempt $i failed"; sleep 60
done
GOT=$(sha256sum bexar-clerk-pages.tgz | cut -d' ' -f1)
if [ "$GOT" != "$WANT" ]; then log "SHA_MISMATCH got $GOT"; echo SHA_MISMATCH > STATUS; exit 2; fi
log "sha256 OK $(stat -c %s bexar-clerk-pages.tgz) bytes"
mkdir -p parts
split -b 3900000 -d -a 3 bexar-clerk-pages.tgz parts/bexar-clerk-pages.tgz.part-
( cd parts; sha256sum bexar-clerk-pages.tgz.part-* > SHA256SUMS; echo "$WANT  bexar-clerk-pages.tgz" >> SHA256SUMS )
rm bexar-clerk-pages.tgz
log "READY $(ls parts | grep -c part-) parts"; echo READY > STATUS
