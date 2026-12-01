# n15/n15r (eviction-aware reports) and n17 (report only, the dead sandbox kept): integrity checks first, then the default
# against the option, paired by pass and seed. Everything is recomputed from the raw files. Passes evict15_<i> have the
# option first, evict15r_<i> the default first, evict17_<i> alternate.
# usage: evict.py <raw_dir>
import glob, json, os, re, statistics as st, sys

R = sys.argv[1]
T95 = {4: 2.776, 5: 2.571, 9: 2.262, 11: 2.201, 19: 2.093}
HOOK = {"evict15": "l4-evict", "evict15r": "l4-evict", "evict17": "l4-evict-keep"}


def mpstat(p, col):
    c, v = None, []
    for l in open(p, errors="replace"):
        f = l.split()
        if col in f:
            c = f.index(col)
        elif c and " all " in l and not l.startswith("Average") and len(f) > c:
            v.append(float(f[c]))
    return v or [float("nan")]


runs = {}
for d in sorted(glob.glob(os.path.join(R, "evict1[57]*_[0-9]", "*_r*"))):
    camp, name = d.replace(os.sep, "/").split("/")[-2:]
    tag, seed = name.rsplit("_r", 1)
    m = json.load(open(d + "/summary.json"))["metrics"]
    wl = [open(p, errors="replace").read() for p in sorted(glob.glob(d + "/worker-*.log"))]
    arm = open(d + "/arm.txt").read()
    confs = [json.loads(x) for x in re.findall(r"worker :\d+ UP (\{.*\})", open(d + "/workers.txt").read())]
    inv, cold = sum(w.count("LambdaFunc.Invoke") for w in wl), sum(w.count("Creating new sandbox") for w in wl)
    runs[camp.rsplit("_", 1)[0], int(camp[-1]), int(seed), tag] = dict(
        n=m["http_reqs"]["count"], thr=m["http_reqs"]["rate"], p95=m["http_req_duration"]["p(95)"], fail=100 * m["http_req_failed"]["value"],
        cold=100 * cold / inv, pos=None, confs=confs, nlogs=len(wl), hash=re.search(r"src=\S+ (\S+)", arm).group(1),
        idle=sum(w.count("evicted while idle") for w in wl),
        kept=sum(len(set(re.findall(r"sandbox (\d+) evicted while idle", w)) & set(re.findall(r"discard sandbox (\d+) due to Unpause", w))) for w in wl),
        forced=sum(w.count("due to Pause error") for w in wl), csteal=st.mean(mpstat(d + "/client.mpstat", "%steal")),
        wsteal=max(max(mpstat(p, "%steal")) for p in glob.glob(d + "/worker-*.mpstat")))
for (c, i, s, t), r in runs.items():
    for l in open(os.path.join(R, "%s_%d" % (c, i), "runs.csv")).read().split("\n")[1:]:
        f = l.split(",")
        if f[0] == t and f[1] == str(s):
            r["pos"] = int(f[2])

print("INTEGRITY")
bad = 0
for (c, i, s, t), r in runs.items():
    p, hook, keep = [], t != "l4-ord-least", t == "l4-evict-keep"
    if r["nlogs"] != 5 or len(r["confs"]) != 5: p.append("%d worker logs, %d configurations" % (r["nlogs"], len(r["confs"])))
    if any(x["signal_evictions"] != hook or x.get("signal_evictions_keep", False) != keep or x["registry_cache_ms"] != 3600000 for x in r["confs"]): p.append("worker configuration")
    base = [{k: v for k, v in x.items() if not k.startswith("signal_evictions")} for x in r["confs"]]
    if any(b != base[0] for b in base): p.append("workers differ")
    if keep and r["kept"] == 0: p.append("no evicted sandbox was unpaused again")
    if (r["idle"] > 0) != hook: p.append("evicted while idle: %d" % r["idle"])
    if r["csteal"] >= 10: p.append("client steal %.1f" % r["csteal"])
    if p: print("  %s_%d r%d %s: %s" % (c, i, s, t, "; ".join(p))); bad += 1
print("  %d runs, %d flagged; binaries and sources: %s; client steal max %.1f%%, worker steal max %.0f%%" % (
    len(runs), bad, sorted({r["hash"] for r in runs.values()}), max(r["csteal"] for r in runs.values()), max(r["wsteal"] for r in runs.values())))
for c in sorted({r[0] for r in runs}):
    print("  %s position of the option: %s" % (c, sorted({runs[r]["pos"] for r in runs if r[0] == c and r[3] == HOOK[c]})))

print("\nPER RUN failed%/cold%/p95 ms/thr, then idle evictions seen by the option, and running sandboxes force-evicted (unplanned)")
for c, i, s in sorted({k[:3] for k in runs}):
    a, b = runs[c, i, s, "l4-ord-least"], runs[c, i, s, HOOK[c]]
    print("  %s_%d seed %d  default %.2f/%.1f/%.0f/%.1f  option %.2f/%.1f/%.0f/%.1f  idle %d; forced default %d option %d" % (
        c, i, s, a["fail"], a["cold"], a["p95"], a["thr"], b["fail"], b["cold"], b["p95"], b["thr"], b["idle"], a["forced"], b["forced"]))

print("\nCASCADING RUNS (failed >= 0.5 %)")
for c in sorted({k[0] for k in runs}):
    for t in ("l4-ord-least", HOOK[c]):
        v = [r["fail"] for k, r in runs.items() if k[0] == c and k[3] == t]
        print("  %-9s %-13s %d of %d, failed max %.2f%%" % (c, t, sum(x >= 0.5 for x in v), len(v), max(v)))


def contrast(keys, label):
    for k, name in (("fail", "failed %"), ("cold", "cold %"), ("p95", "p95 ms"), ("thr", "throughput req/s")):
        x = [runs[c, i, s, HOOK[c]][k] - runs[c, i, s, "l4-ord-least"][k] for c, i, s in keys]
        m, h = st.mean(x), T95[len(x) - 1] * st.stdev(x) / len(x) ** 0.5
        print("  %-14s %-17s option - default %+.2f [%+.2f, %+.2f] n=%d, sign same in %d" % (
            label, name, m, m - h, m + h, len(x), sum((v < 0) == (m < 0) for v in x)))


print("\nCONTRASTS paired by pass and seed, mean and 95% t interval of the pairs (n15r primary)")
for c in sorted({k[0] for k in runs}):
    keys = sorted({k[:3] for k in runs if k[0] == c})
    contrast(keys, c)
    for s in (6, 7):
        sub = [k for k in keys if k[2] == s]
        if len(sub) >= 5:
            contrast(sub, "%s seed %d" % (c, s))
