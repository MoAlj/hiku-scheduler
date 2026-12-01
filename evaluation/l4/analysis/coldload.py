# n13 (cold starts while the scheduler is loaded): integrity checks first, then the contrasts of the analysis plan.
# Everything is recomputed from the raw files, not from runs.csv.
# A worker missing from the final /stats read is filled from k6's own counters (to_worker<i>, cold_starts), which are
# compared with /stats in the other runs. --without=rate,tag,rep leaves a run out (repeatable), for sensitivity.
# Mean in flight after warm-up over the rate is the mean latency (Little's law); the k6 p95 of the whole run also
# covers the start-up backlog, so it is only listed.
# usage: coldload.py <raw_dir> [--without=8000,l7-pull,3 ...]
import glob, json, os, re, statistics as st, sys

R = sys.argv[1]
SKIP = {(int(a), t, int(k)) for a, t, k in (x[10:].split(",") for x in sys.argv[2:] if x.startswith("--without="))}
ARMS = {"l7-pull": None, "l4-ord-least": ("3", "3"), "l4-ord-least-0ms": ("3", "3"), "l4-wr-least": ("0", "3")}
T95 = {2: 4.303, 3: 3.182, 4: 2.776}
MARGIN = 0.1


def steal(p):   # %steal samples of an mpstat log (worker-<i>.nstat ends with one)
    c, s = None, []
    for l in open(p, errors="replace"):
        f = l.split()
        if "%steal" in f:
            c = f.index("%steal")
        elif c and " all " in l and not l.startswith("Average") and len(f) > c:
            s.append(float(f[c]))
    return s or [float("nan")]


def lines(p):
    return [[float(x) for x in l.split()] for l in open(p) if len(l.split()) == 3]


runs = {}
for d in sorted(glob.glob(os.path.join(R, "coldload13_[0-9]*", "*_r*"))):
    rate = int(os.path.basename(os.path.dirname(d)).split("_")[1])
    tag, rep = os.path.basename(d).rsplit("_r", 1)
    m = json.load(open(d + "/summary.json"))["metrics"]
    final, warm = lines(d + "/stats.txt"), [lines(d + "/stats_warm-%d.txt" % i)[0] for i in range(5)]
    n, drop = m["http_reqs"]["count"], m.get("dropped_iterations", {}).get("count", 0)
    k6cold = m["cold_starts"]["count"]
    r = dict(thr=m["http_reqs"]["rate"], p95=m["http_req_duration"]["p(95)"], drop=100 * drop / (n + drop),
             fail=100 * m["http_req_failed"]["value"], steal=st.mean(steal(d + "/client.mpstat")), note="", k6diff=0)
    if len(final) == 5:
        r["k6diff"] = k6cold - sum(f[1] for f in final)
    else:
        miss = [i for i in range(5) if m["to_worker%d" % (i + 1)]["count"] not in [f[0] for f in final]]
        assert len(miss) == 1 and len(final) == 4, d
        r["note"] = "final stats of 4 workers, index %d filled from k6" % miss[0]
        final.insert(miss[0], [m["to_worker%d" % (miss[0] + 1)]["count"], k6cold - sum(f[1] for f in final), 0])
    r["served"] = abs(sum(f[0] for f in final) - n) / n
    r["wreq"] = sum(f[0] - w[0] for f, w in zip(final, warm))
    r["wcold"] = sum(f[1] - w[1] for f, w in zip(final, warm))
    r["cold"] = 100 * r["wcold"] / r["wreq"]
    vu = re.findall(r"running \((?:(\d+)m)?([\d.]+)s\), (\d+)/", open(d + "/k6.log", errors="replace").read())
    r["lat"] = 1000 * st.mean(int(v) for a, b, v in vu if 60 <= int(a or 0) * 60 + float(b) < 180) / rate
    ws = [steal(d + "/worker-%d.nstat" % i) for i in range(1, 6)]
    r["wsteal"], r["wstealmax"] = st.mean(st.mean(w) for w in ws), max(max(w) for w in ws)
    idle = [float(l.split()[-1]) for l in open(d + "/mpstat_cpu.log", errors="replace") if " all " in l and not l.startswith("Average")]
    r["cpu"] = 100 - st.mean(idle)
    log = open(d + "/sched.log", errors="replace").read()
    r["sig"] = int((re.findall(r"signals=(\d+)", log) or ["0"])[-1])
    r["strat"] = (re.findall(r"strategy=(\d+) fallback=(\d+)", log) or [None])[0]
    runs[rate, tag, int(rep)] = r

A = list(runs.values())
print("INTEGRITY (strategy lines exist for the L4 arms only)")
for (rate, tag, rep), r in runs.items():
    p = []
    if r["strat"] != ARMS[tag]: p.append("strategy %s" % (r["strat"],))
    if r["steal"] >= 10: p.append("client steal %.1f" % r["steal"])
    if r["drop"] >= 1: p.append("dropped %.2f%%" % r["drop"])
    if abs(r["thr"] / rate - 1) > 0.01: p.append("rate %.1f" % r["thr"])
    if r["served"] > 0.001: p.append("workers and k6 differ by %.2f%%" % (100 * r["served"]))
    if r["note"]: p.append(r["note"])
    if p: print("  %d %s r%d: %s" % (rate, tag, rep, "; ".join(p)))
print("  runs %d; client steal max %.1f%%, dropped max %.2f%%, failed max %.3f%%" % (
    len(A), max(r["steal"] for r in A), max(r["drop"] for r in A), max(r["fail"] for r in A)))
print("  k6 and /stats cold starts differ in %d runs, by at most %d" % (
    sum(r["k6diff"] != 0 for r in A), max(abs(r["k6diff"]) for r in A)))
print("  worker steal (5-s samples) max %.0f%%, not part of the plan's checks" % max(r["wstealmax"] for r in A))
for rate in (3000, 8000):
    x = [runs[rate, "l4-ord-least-0ms", k]["sig"] / runs[rate, "l4-ord-least", k]["sig"] for k in range(1, 6)]
    print("  signals 0 ms over 10 ms at %d: %.1f-%.1fx" % (rate, min(x), max(x)))


def f(k, v):
    return "%.*f [%.*f, %.*f]" % (k, st.mean(v), k, min(v), k, max(v))


print("\nPER ARM, mean [min, max]")
for rate in (3000, 8000):
    for t in ARMS:
        rs = [runs[rate, t, k] for k in range(1, 6)]
        print("  %d %-17s cold%% %s (cold starts %d) | mean latency %s ms | worker steal %s%% | whole-run p95 %s" % (
            rate, t, f(4, [r["cold"] for r in rs]), sum(r["wcold"] for r in rs), f(1, [r["lat"] for r in rs]),
            f(1, [r["wsteal"] for r in rs]), f(0, [r["p95"] for r in rs])))

print("\nPER RUN cold%% / mean latency ms / worker steal%% (8000)" % ())
for t in ARMS:
    print("  %-17s %s" % (t, "  ".join("%.4f/%.0f/%.1f" % (runs[8000, t, k]["cold"], runs[8000, t, k]["lat"], runs[8000, t, k]["wsteal"]) for k in range(1, 6))))


def contrast(rate, a, b, key="cold", verdict=False):
    x = [runs[rate, a, k][key] - runs[rate, b, k][key] for k in range(1, 6) if not {(rate, a, k), (rate, b, k)} & SKIP]
    m, h = st.mean(x), T95[len(x) - 1] * st.stdev(x) / len(x) ** 0.5
    v = "" if not verdict else "inside the margin" if -MARGIN < m - h and m + h < MARGIN else "not shown inside"
    print("  %d %-17s - %-17s %+.3f [%+.3f, %+.3f] n=%d %s" % (rate, a, b, m, m - h, m + h, len(x), v))


print("\nPRIMARY cold-start %% after warm-up, paired, 95%% t%s" % (" without %s" % sorted(SKIP) if SKIP else ""))
for rate in (3000, 8000):
    for t in list(ARMS)[1:]:
        contrast(rate, t, "l7-pull", verdict=True)
print("\nSECONDARY cold-start %")
for rate in (3000, 8000):
    contrast(rate, "l4-ord-least", "l4-ord-least-0ms")
    contrast(rate, "l4-ord-least", "l4-wr-least")
print("\nSECONDARY mean latency after warm-up (ms)")
for rate in (3000, 8000):
    contrast(rate, "l4-ord-least", "l7-pull", "lat")
