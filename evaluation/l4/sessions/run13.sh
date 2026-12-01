#!/bin/bash
# Sessions n13p (pilot) and n13 (cold starts while the scheduler is loaded). Retries the whole session while it fails
# before the loop starts (gate, setup), 20 min apart.
# usage: run13.sh <n13p|n13>
cd /root/rt/pw
s=$1
for a in $(seq 1 12); do
  bash evaluation/l4/harness/chain.sh /root/rt/prework/$s.steps > /root/rt/prework/${s}_try$a.log 2>&1
  grep -q "SESSION DONE" /root/rt/prework/${s}_try$a.log && break
  grep -q "coldload_loop" /root/rt/prework/${s}_try$a.log && break
  [ -e /root/rt/prework/stop13 ] && break
  sleep 1200
done
echo ALL DONE $(date) >> /root/rt/prework/$s.done
