# n14b and n16b (replicated Hiku proxies against several L4 schedulers; h-p<n> gives each proxy a partition of the
# functions): integrity checks, then the cost of splitting, paired by replay window. Everything is recomputed from the raw
# files. usage: replica.py <campaign_dir>
import csv, glob, json, os, re, statistics as st, sys

R = sys.argv[1]
T95 = {4: 2.776}


def mpstat(p, col):
    c, v = None, []
    for l in open(p, errors="replace"):
        f = l.split()
        if col in f:
            c = f.index(col)
        elif c and " all " in l and not l.startswith("Average") and len(f) > c:
            v.append(float(f[c]))
    return v or [float("nan")]


pos = {(r["tag"], int(r["rep"])): int(r["pos"]) for r in csv.DictReader(open(os.path.join(R, "runs.csv")))}
ARMS = [t for t in ("h-s1", "h-s2", "h-s4", "h-p4", "c10-s1", "c10-s2", "c10-s4") if (t, 1) in pos]
runs = {}
for tag in ARMS:
    for rep in range(1, 6):
        d = os.path.join(R, "%s_r%d" % (tag, rep))
        ms = [json.load(open(p))["metrics"] for p in sorted(glob.glob(d + "/summary-*.json"))]
        wl = [open(p, errors="replace").read() for p in sorted(glob.glob(d + "/worker-*.log"))]
        confs = [json.loads(x) for x in re.findall(r"worker :\d+ UP (\{.*\})", open(d + "/workers.txt").read())]
        n = sum(m["http_reqs"]["count"] for m in ms)
        inv = [w.count("LambdaFunc.Invoke") for w in wl]
        runs[tag, rep] = dict(nk6=len(ms), n=n, inv=sum(inv), confs=confs, nlogs=len(wl),
            cold=100 * sum(w.count("Creating new sandbox") for w in wl) / sum(inv),
            p95=st.mean(m["http_req_duration"]["p(95)"] for m in ms), fail=100 * sum(m["http_req_failed"]["value"] * m["http_reqs"]["count"] for m in ms) / n,
            csteal=st.mean(mpstat(d + "/client.mpstat", "%steal")), ssteal=max(st.mean(mpstat(p, "%steal")) for p in glob.glob(d + "/mpstat-*.log")),
            wsteal=[st.mean(mpstat(p, "%steal")) for p in glob.glob(d + "/worker-*.mpstat")],
            src=re.search(r"src=(\S+ \S+) worker=(\S+)", open(d + "/arm.txt").read()).groups(), part="PART=1" in open(d + "/arm.txt").read(),
            fnf=sum(w.count("lambda not found") for w in wl),
            cpu=[(100 - st.mean(mpstat(p, "%idle"))) * int(re.search(r"\((\d+) CPU\)", open(p).read()).group(1)) / 100 for p in sorted(glob.glob(d + "/mpstat-*.log"))])

print("INTEGRITY")
bad = 0
for (t, rep), r in runs.items():
    h, p = t.startswith("h"), []
    if r["nk6"] != 4 or r["nlogs"] != 5 or len(r["confs"]) != 5: p.append("%d k6, %d logs, %d configs" % (r["nk6"], r["nlogs"], len(r["confs"])))
    if any(x != r["confs"][0] for x in r["confs"]): p.append("workers differ")
    c = r["confs"][0]
    if c["destroy_to_peers"] != h: p.append("destroy_to_peers %s" % c["destroy_to_peers"])
    if h and c["scheduler_peers"].count(":9020") != 4: p.append("peers %s" % c["scheduler_peers"])
    if c["registry_cache_ms"] != 3600000: p.append("reload")
    if r["part"] != t.startswith("h-p"): p.append("PART=%s" % r["part"])
    if r["fnf"] > 20: p.append("%d functions not found" % r["fnf"])
    if abs(r["inv"] / r["n"] - 1) > 0.001: p.append("workers %d, k6 %d" % (r["inv"], r["n"]))
    if r["csteal"] >= 10: p.append("client steal %.1f" % r["csteal"])
    if max(r["wsteal"]) >= 5 or r["ssteal"] >= 5: p.append("steal worker %.1f scheduler %.1f (listed, kept)" % (max(r["wsteal"]), r["ssteal"]))
    if p: print("  %s r%d: %s" % (t, rep, "; ".join(p))); bad += 1
print("  %d runs expected, %d read, %d flagged; sources %s; client steal max %.1f%%, scheduler steal (run mean) max %.1f%%, worker steal (run mean) max %.1f%%" % (
    5 * len(ARMS), len(runs), bad, sorted({r["src"] for r in runs.values()}), max(r["csteal"] for r in runs.values()),
    max(r["ssteal"] for r in runs.values()), max(max(r["wsteal"]) for r in runs.values())))
if "h-p4" in ARMS:
    for t in ("h-s4", "h-p4"):
        print("  busy cores per proxy, %s: %s" % (t, " | ".join(" ".join("%.2f" % c for c in runs[t, k]["cpu"]) for k in range(1, 6))))
print("  positions per arm: %s" % {t: sorted(pos[t, k] for k in range(1, 6)) for t in ARMS})

print("\nPER ARM, cold %% by window 1-5 / mean / failed %% / p95 ms")
for t in ARMS:
    v = [runs[t, k] for k in range(1, 6)]
    print("  %-7s cold %s  mean %.2f  fail %s  p95 %.0f" % (t, " ".join("%5.2f" % r["cold"] for r in v), st.mean(r["cold"] for r in v),
        " ".join("%.2f" % r["fail"] for r in v), st.mean(r["p95"] for r in v)))


def report(label, key, f):
    x = [f(k) for k in range(1, 6)]
    m, h = st.mean(x), T95[4] * st.stdev(x) / 5 ** 0.5
    print("  %-36s %-5s %+.2f [%+.2f, %+.2f]  per window %s" % (label, key, m, m - h, m + h, " ".join("%+.2f" % v for v in x)))


for key in ("cold", "p95", "fail"):
    print("\nCONTRASTS %s" % key)
    g = lambda t, k: runs[t, k][key]
    for f in (2, 4):
        if not ("h-s%d" % f in ARMS): continue
        for x in ("h", "c10"):
            report("%s-s%d - %s-s1" % (x, f, x), key, lambda k, f=f, x=x: g("%s-s%d" % (x, f), k) - g("%s-s1" % x, k))
        report("(h - c10) at %d minus at 1" % f, key, lambda k, f=f: (g("h-s%d" % f, k) - g("h-s1", k)) - (g("c10-s%d" % f, k) - g("c10-s1", k)))
    if "h-p4" in ARMS:
        for a, b in (("h-p4", "h-s1"), ("h-s4", "h-p4"), ("h-p4", "c10-s4")):
            report("%s - %s" % (a, b), key, lambda k, a=a, b=b: g(a, k) - g(b, k))
    for f in (f for f in (1, 2, 4) if "h-s%d" % f in ARMS):
        report("h-s%d - c10-s%d" % (f, f), key, lambda k, f=f: g("h-s%d" % f, k) - g("c10-s%d" % f, k))
