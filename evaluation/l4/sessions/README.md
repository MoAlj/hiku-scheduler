# Cloud sessions of the reruns

The step files and loops exactly as they ran for the campaigns of releases
[thesis-v2](https://github.com/Romercor/hiku-scheduler/releases/tag/thesis-v2) (`n1` to `n12c`) and
[thesis-v3](https://github.com/Romercor/hiku-scheduler/releases/tag/thesis-v3) (`n13p` to `n17`). They ran from a work copy of this
repository at `/root/rt/pw` and kept their logs in `/root/rt/prework`; to run one again, replace these two paths with the
repository root and a folder of your own. A session is a step file run by `harness/chain.sh` (one step per line, the
session stops at the first failed step and destroys the cluster), started by its `run*.sh`, which retries a session
that fails before its first campaign starts. `tf_*.tfvars` are the cluster layouts, copied to
`terraform-upcloud/terraform.tfvars` by the first step.

| Session | Layout | Campaigns |
|---|---|---|
| `n1`, `n1c` (`run_all.sh`, `retry_n1.sh`) | `tf_ol` | `rl1`, `top1`; `bur3` |
| `n2` | `tf_sat` | `sat5_*` (`sat_loop.sh`) |
| `n3` (`wait_n3.sh`) | `tf_sat` | `sat6_*`, `gw_*` (`sat6_loop.sh`, `gw_loop.sh`) |
| `n7` (`run7.sh`) | `tf_sat` | `sat7_*`, `lim7_*`, round 1 of `cal7` (moved to `n7_cal7_round1`) |
| `n7b` (`run7b.sh`) | `tf_sat` | `cal7*`, `gw7*` (`cal7_loop.sh`, `gw7_loop.sh`; nginx configuration from `gen_gw.py`) |
| `n8` (`run8.sh`) | `tf_ol` | `pilot_s8`, `pilot_ibm8_*`, `final_paper8`, `final_ibm8`, `rq3_ibm8`, `ref_s8_*` |
| `n9` (`run9.sh`) | `tf_ol` | `pilot_s9`, `conn3_ibm9`, `loss4_ibm9`, `pad4_ibm9`, `agelimit_ibm9` (stopped), `ref_s9_1` |
| `n9b` (`run9b.sh`) | `tf_ol` | `pilot_s9b`, `final_ibm8_r2`, `agelimit_ibm9b`, `skew3_9b`, `top_9b`, `open3_9b`, `ref_s9b_*` |
| `n10`, `n10b` (`run10.sh`, `run10b.sh`) | `tf_multi` | `pilot_s10`, `multi3_ibm10`; `pilot_s10b`, `multi3_ibm10_r4` |
| `n12`, `n12c` (`run12.sh`) | `tf_sat` | `sat8_*`, `sat8_stolen` (`sat8_loop.sh`, then `sat8b_loop.sh`; arms in `sat8_arms/`) |
| `n13p`, `n13` (`run13.sh`) | `tf_sat` | `coldload_pilot_*`; `coldload13_*`, `coldload13_stolen` (`coldload_loop.sh`) |
| `n14`, `n14b` (`run14.sh`) | `tf_multi` | `replica_pilot14` (first try, the L7 configuration reached only the first scheduler); `replica_pilot14b`, `replica_ibm14` |
| `n15`, `n15r` (`run14.sh`) | `tf_ol` | `pilot_s15`, `evict_pilot15_*`, `evict15_*`; `pilot_s15r`, `evict15r_*` |
| `n16`, `n16b` (`run14.sh`) | `tf_multi` | `replica_pilot16`, `replica_ibm16` (aborted, kept as `*_aborted`); `replica_pilot16b`, `replica_ibm16b` |
| `n17` (`run14.sh`) | `tf_ol` | `pilot_s17`, `evict17_*` |

Gates before a session's campaigns: the scheduler's speed check in the second step (replace the scheduler machine while
a fixed CPU loop takes more than 0.40 s), `harness/gate.py` on the pilot run, `pilot_ladder.sh` with `gate_replay.py`
(the highest replay mean that the cluster serves) and, for `n12`, `n13p` and `n13`, `gate12.sh` (scheduler speed and client CPU steal).

`n14` to `n17` ran on a worker built with `signal_evictions` and `destroy_to_peers` (both off unless an arms file sets them).
`n16` and `n16b` copied the partitioned-proxy changes of `load_test.js`, `harness/multi.sh` and `harness/arms_check.py` from a
staging folder before their commit; they are the versions in this commit. `n17` installed a worker built with
`n17_report_only.patch` (release thesis-v3), which adds `signal_evictions_keep` (count an evicted idle instance as gone but keep
its sandbox) and its default in `harness/reset_ol.sh`; this option is not in the repository. `run14.sh` stops retrying when the
account's credits fall below `FLOOR`. `n13p` and `n13` ran with an earlier `harness/pool.sh` and `pool_row.py`, which read each worker's final
`/stats` once; one read was lost in `coldload13_8000/l4-ord-least-0ms_r4` (`analysis/coldload.py` fills it from k6's counters).
The versions in this commit retry the read and mark a run with a missing worker.
