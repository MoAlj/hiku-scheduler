#!/bin/bash
# Cold starts while the scheduler is loaded: the arms of harness/arms/coldload.txt with one request per instance
# (warm 50 ms, cold +250 ms, keep-alive 30 s) at constant rates, one connection per call; 180 s per run, cold starts
# counted after the first 60 s (pool.sh WARMUP), as the first instances of every function are cold in every arm.
# A run whose client shows >= 10 % mean steal (or that has no k6 summary) is moved to <prefix>_stolen and repeated
# after 5 min, at most 4 attempts, as in sat8_loop.sh. Rates and arms alternate their order.
# usage: coldload_loop.sh <campaign_prefix> <reps> <rates...>
set -e
cd /root/rt/pw
P=$1 REPS=$2; shift 2; RATES="$*"
A=evaluation/l4/harness/arms/coldload.txt R=results/l4 S=results/l4/${P}_stolen
mkdir -p $S
steal() { awk '/%steal/ {for (i=1;i<=NF;i++) if ($i=="%steal") c=i} / all / && !/Average/ && c {s+=$c; n++} END {if (n) printf "%.1f", s/n; else print 99}' "$1"; }
one() {   # rate arm_line rep
  local tag=${2%% *} c=${P}_$1 d st f
  d=$R/${P}_$1/${tag}_r$3
  f=$(mktemp); echo "$2" > $f
  for t in 1 2 3 4; do
    env PREVUS=4000 MAXVUS=10000 RATE=$1 NOKA=1 WARM=50 COLD=250 KEEP=30 DUR=180s WARMUP=60 bash evaluation/l4/harness/pool.sh run $c $f 1 $3
    st=$(steal $d/client.mpstat 2>/dev/null) || st=99
    [ -f $d/summary.json ] || st=99
    echo "$1,$tag,$3,$t,$st" >> $R/${P}_steal.csv
    echo "  client steal $st % (attempt $t)"
    awk -v s=$st 'BEGIN {exit !(s >= 10)}' || break
    [ $t = 4 ] && break
    mkdir -p $S/$c && mv $d $S/$c/${tag}_r$3_a$t
    sed -i "/^$tag,$3,/d" $R/$c/runs.csv 2>/dev/null || true
    sleep 300
  done
  rm -f $f
}
mapfile -t ARMS < <(grep -vE '^\s*(#|$)' $A)
for rep in $(seq 1 $REPS); do
  rates=$RATES; [ $((rep % 2)) = 0 ] && rates=$(echo $RATES | tr " " "\n" | tac | paste -sd" ")
  for r in $rates; do
    idx=$(seq 0 $((${#ARMS[@]} - 1))); [ $((rep % 2)) = 0 ] && idx=$(echo $idx | tr " " "\n" | tac)
    for i in $idx; do one $r "${ARMS[$i]}" $rep; done
  done
done
for r in $RATES; do cp $A $R/${P}_$r/arms.txt; done
