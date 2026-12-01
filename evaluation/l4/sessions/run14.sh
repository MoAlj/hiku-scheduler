#!/bin/bash
# Sessions n14 (replicated Hiku against several L4 schedulers) and n15 (eviction-aware reports), one cluster at a
# time, on the OpenLambda build with signal_evictions and destroy_to_peers. Retries a session while it fails before
# its campaigns start (gate, setup), 20 min apart.
# usage: run14.sh <n14|n14b|n15|n15r|n16b|n17> [session_to_wait_for]
cd /root/rt/pw
s=$1
[ -n "${2:-}" ] && until [ -e /root/rt/prework/$2.done ]; do sleep 60; done
export RELOAD_MS=3600000
for a in $(seq 1 ${TRIES:-12}); do
  bash evaluation/l4/harness/chain.sh /root/rt/prework/$s.steps > /root/rt/prework/${s}_try$a.log 2>&1
  grep -q "SESSION DONE" /root/rt/prework/${s}_try$a.log && break
  grep -q "runfile replica_ibm\|run evict[0-9]" /root/rt/prework/${s}_try$a.log && break
  [ -e /root/rt/prework/stop14 ] && break
  python3 -c "import re,sys; c=re.findall(r'credits: ([0-9.]+)', open('/root/rt/prework/${s}_try$a.log').read()); sys.exit(0 if c and float(c[-1]) < ${FLOOR:-0} else 1)" && break
  sleep 1200
done
echo ALL DONE $(date) >> /root/rt/prework/$s.done
