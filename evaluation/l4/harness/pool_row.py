# Turns one run of pool.sh into a row of runs.csv: cold starts and instance-seconds from the
# workers' /stats, latency from k6.
# Why: poolbackend.go writes no OpenLambda log, so row.py cannot read these runs.
# With a warm-up snapshot (pool.sh WARMUP), the last four columns count requests and cold starts after it, as the
# first instances of every function are cold in every arm; dropped are the requests k6 could not start.
# args: campaign_dir tag rep position conc n_workers
import glob, json, os, sys

out, tag, rep, pos, conc = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
nw = int(sys.argv[6])
d = os.path.join(out, "%s_r%d" % (tag, rep))
st = [l.split() for l in open(os.path.join(d, "stats.txt")) if len(l.split()) == 3]
reqs, cold, isec = sum(int(s[0]) for s in st), sum(int(s[1]) for s in st), sum(float(s[2]) for s in st)
m = json.load(open(os.path.join(d, "summary.json")))["metrics"]
dur = m["http_req_duration"]
thr, fail = m["http_reqs"]["rate"], 100.0 * m["http_req_failed"]["value"]
idle = [float(l.split()[-1]) for l in open(os.path.join(d, "mpstat.log"), errors="replace")
        if " all " in l and not l.startswith("Average")]
cpu = 100.0 - sum(idle) / len(idle) if idle else 0.0
coldpct = 100.0 * cold / reqs if reqs else 0.0
warm = [l.split() for p in glob.glob(os.path.join(d, "stats_warm-*.txt")) for l in open(p) if len(l.split()) == 3]
wreqs = reqs - sum(int(s[0]) for s in warm) if warm else reqs
wcold = cold - sum(int(s[1]) for s in warm) if warm else cold
wpct = 100.0 * wcold / wreqs if wreqs and (not warm or len(warm) == len(st)) else float("nan")   # a worker is missing
dropped = int(m.get("dropped_iterations", {}).get("count", 0))
print("%-22s pos%d workers %d/%d %7d %7.1f/s p50 %6.1f p95 %7.1f p99 %7.1f cold %5.2f%% (after warm-up %5.3f%%) inst-s %8.0f fail %5.2f%% dropped %d cpu %4.1f%%"
      % ("%s r%d" % (tag, rep), pos, len(st), nw, reqs, thr, dur["med"], dur["p(95)"], dur["p(99)"], coldpct, wpct, isec, fail, dropped, cpu))
csv = os.path.join(out, "runs.csv")
new = not os.path.exists(csv)
with open(csv, "a", newline="") as f:
    if new:
        f.write("tag,rep,pos,conc,requests,throughput,p50,p95,p99,fail_pct,cold_starts,cold_pct,inst_seconds,sched_cpu,"
                "win_requests,win_cold_starts,win_cold_pct,dropped\n")
    f.write("%s,%d,%d,%d,%d,%.2f,%.3f,%.3f,%.3f,%.4f,%d,%.3f,%.1f,%.2f,%d,%d,%.4f,%d\n"
            % (tag, rep, pos, conc, reqs, thr, dur["med"], dur["p(95)"], dur["p(99)"], fail, cold, coldpct, isec, cpu,
               wreqs, wcold, wpct, dropped))
