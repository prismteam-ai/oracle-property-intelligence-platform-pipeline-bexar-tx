#!/bin/bash
set -u
cd ~/gapfill
/home/user/workspace/.amp/in/orb-backup/s3.sh s3 cp --only-show-errors s3://$(. ~/.config/bexar/filebase.env; echo $FILEBASE_BUCKET)/transfer/bexar-clerk-pages.tgz bexar-clerk-pages.tgz && sha256sum bexar-clerk-pages.tgz > dl.sha && echo DL_DONE
