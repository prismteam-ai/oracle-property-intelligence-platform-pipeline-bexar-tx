#!/bin/bash
# npm run verify (Atlas CI gate) on the part 6 branch; origin/main temporarily = upstream/main (the fork's is stale).
cd ~/code/atlas; export PATH=$HOME/bexar-data/bin:$PATH ELEPHANT_CLI=$HOME/bexar-data/bin/elephant-cli
if [ ! -f /tmp/verify9.exit ]; then
  OLD=$(git rev-parse refs/remotes/origin/main); git update-ref refs/remotes/origin/main upstream/main
  npm run verify > /tmp/verify9.log 2>&1; echo "exit $?" > /tmp/verify9.exit
  git update-ref refs/remotes/origin/main $OLD
fi
exec sleep infinity
