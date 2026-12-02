#!/bin/bash
cd ~/code/atlas; export PATH=$HOME/bexar-data/bin:$PATH
[ -f /tmp/verify7.exit ] || { npm run verify > /tmp/verify7.log 2>&1; echo "exit $?" > /tmp/verify7.exit; }
exec sleep infinity
