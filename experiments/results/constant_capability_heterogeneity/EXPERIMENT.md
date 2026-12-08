# Stage 4: E2 constant nominal capability experiment

E1/Stage 3 is preserved separately in `../processing_heterogeneity/`. No E1 CSV is merged or overwritten.

## A. Load characterization

Only global Poisson arrival rate changes. Factors are all 1.0. Each rate uses random and all seeds 1..20.

| Rate | Mean latency | Mean p95 | Mean max queue | Mean drops | Mean throughput | Mean horizon |
| --- | --- | --- | --- | --- | --- | --- |
| 0.035 | 110.135 | 310.434 | 0 | 0 | 0.0350337 | 570902 |
| 0.35 | 110.134 | 310.434 | 0 | 0 | 0.347988 | 57475.8 |
| 3.5 | 110.17 | 310.499 | 1.5 | 0 | 3.13974 | 6373.48 |
| 7.0 | 110.472 | 310.774 | 2.8 | 0 | 5.57079 | 3595.05 |
| 14.0 | 113.091 | 314.567 | 4.05 | 0 | 8.923 | 2248.32 |
| 21.0 | 140.871 | 359.49 | 12.5 | 0 | 10.7245 | 1875.42 |
| 28.0 | 221.965 | 548.428 | 20 | 392.9 | 10.1875 | 1930.52 |
| 42.0 | 265.673 | 627.73 | 20 | 3564.85 | 9.55301 | 1727.33 |

Operating points were selected from these observations before E2 scheduler comparisons:

- **low**, rate 0.35: mean latency 110.134, mean p95 310.434, mean max queue 0, mean drops 0, throughput 0.347988.
- **medium**, rate 14.0: mean latency 113.091, mean p95 314.567, mean max queue 4.05, mean drops 0, throughput 8.923.
- **high**, rate 21.0: mean latency 140.871, mean p95 359.49, mean max queue 12.5, mean drops 0, throughput 10.7245.
- **near_saturation**, rate 28.0: mean latency 221.965, mean p95 548.428, mean max queue 20, mean drops 392.9, throughput 10.1875.

The seed-1 run at every coarse rate was repeated: submitted-input and event-trace hashes and all deterministic metrics matched. All 160 characterization runs succeeded. No production change was required. This is an empirical load classification, not a target utilization assumption.

## B. Constant-capability control

Workers 0..255 are class A; 256..511 class B, fixed for every run. H0=1/1, H1=0.9/1.1, H2=0.75/1.25, H3=0.5/1.5. Python configuration checks, the C++ observer, and all 512 worker records verify the arithmetic mean factor is 1.0 at every level. Each worker retains 1 core / 4096 MB / 200 MB and functions retain 0.2 cores / 64 MB / 5 MB.

Processing factors are synthetic normalized service rates. Duration is reference service time divided by factor, without mutating the reference. This is not a validated CPU model.

## C. Smoke

| Load | H | Mean latency | p95 | Completed | Dropped | Max queue | A executions | B executions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| medium | H0 | 113.30549926609856 | 317.73603945950686 | 20000 | 0 | 4 | 9846 | 10154 |
| medium | H3 | 127.28775806625096 | 415.0173497336936 | 20000 | 0 | 5 | 6892 | 13108 |
| high | H0 | 143.9547521605017 | 369.24384808135335 | 20000 | 0 | 12 | 9912 | 10088 |
| high | H3 | 156.73485061561513 | 480.12618083516725 | 20000 | 0 | 13 | 6134 | 13866 |

H0 trace and workload hashes matched Stage 4A exactly at medium and high load. H0/H3 input hashes matched, only factors differed, and both classes executed work.

## D. Matrix status

{
  "expected_runs": 1280,
  "successful_runs": 1280,
  "failed_runs": 0
}

## E. Aggregate outcomes

Each cell is an across-seed mean; n=20 per complete group.

| Scheduler | Load | H | Mean latency | Mean p95 | Completed | Dropped | Max queue | Throughput |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| helper | high | H0 | 139.097 | 356.304 | 20000 | 0 | 11.75 | 10.6489 |
| helper | high | H1 | 139.408 | 360.562 | 20000 | 0 | 12.6 | 10.2621 |
| helper | high | H2 | 141.562 | 379.792 | 20000 | 0 | 12.3 | 9.37372 |
| helper | high | H3 | 151.194 | 472.244 | 20000 | 0 | 13.3 | 7.31325 |
| helper | low | H0 | 110.065 | 310.374 | 20000 | 0 | 0 | 0.347988 |
| helper | low | H1 | 111.114 | 314.664 | 20000 | 0 | 0 | 0.347879 |
| helper | low | H2 | 116.843 | 340.696 | 20000 | 0 | 0 | 0.347355 |
| helper | low | H3 | 143.572 | 472.243 | 20000 | 0 | 0 | 0.345364 |
| helper | medium | H0 | 111.64 | 313.226 | 20000 | 0 | 4.15 | 8.93715 |
| helper | medium | H1 | 111.963 | 315.371 | 20000 | 0 | 4.15 | 8.73509 |
| helper | medium | H2 | 114.12 | 331.521 | 20000 | 0 | 4.2 | 8.23593 |
| helper | medium | H3 | 122.038 | 400.285 | 20000 | 0 | 4.35 | 6.86867 |
| helper | near_saturation | H0 | 220.042 | 544.327 | 19560.3 | 439.7 | 20 | 10.1867 |
| helper | near_saturation | H1 | 220.761 | 552.22 | 19577.7 | 422.3 | 20 | 9.73137 |
| helper | near_saturation | H2 | 225.168 | 588.455 | 19543.1 | 456.9 | 20 | 8.94597 |
| helper | near_saturation | H3 | 244.87 | 782.443 | 19476.7 | 523.35 | 20 | 6.55823 |
| openwhisk | high | H0 | 139.068 | 357.373 | 20000 | 0 | 11.8 | 10.5584 |
| openwhisk | high | H1 | 139.739 | 362.089 | 20000 | 0 | 12.65 | 10.3126 |
| openwhisk | high | H2 | 142.473 | 382.156 | 20000 | 0 | 12.45 | 9.76544 |
| openwhisk | high | H3 | 153.395 | 482.526 | 20000 | 0 | 13.5 | 7.5909 |
| openwhisk | low | H0 | 110.065 | 310.374 | 20000 | 0 | 0.05 | 0.347988 |
| openwhisk | low | H1 | 111.315 | 315.772 | 20000 | 0 | 0.05 | 0.348018 |
| openwhisk | low | H2 | 117.372 | 343.062 | 20000 | 0 | 0.05 | 0.347605 |
| openwhisk | low | H3 | 145.02 | 477.875 | 20000 | 0 | 0.15 | 0.345991 |
| openwhisk | medium | H0 | 111.917 | 313.492 | 20000 | 0 | 4.15 | 8.94805 |
| openwhisk | medium | H1 | 112.627 | 317.264 | 20000 | 0 | 4.15 | 8.85093 |
| openwhisk | medium | H2 | 115.892 | 335.628 | 20000 | 0 | 4.3 | 8.36634 |
| openwhisk | medium | H3 | 127.55 | 420.946 | 20000 | 0 | 4.65 | 6.8051 |
| openwhisk | near_saturation | H0 | 219.641 | 545.174 | 19533.8 | 466.25 | 20 | 10.1403 |
| openwhisk | near_saturation | H1 | 220.125 | 551.844 | 19553.3 | 446.65 | 20 | 9.8274 |
| openwhisk | near_saturation | H2 | 225.077 | 589.488 | 19488.2 | 511.85 | 20 | 8.92747 |
| openwhisk | near_saturation | H3 | 246.374 | 788.647 | 19474 | 525.95 | 20 | 6.43948 |
| random | high | H0 | 140.871 | 359.49 | 20000 | 0 | 12.5 | 10.7245 |
| random | high | H1 | 141.333 | 363.126 | 20000 | 0 | 12.7 | 10.2877 |
| random | high | H2 | 144.241 | 384.401 | 20000 | 0 | 12.7 | 9.45661 |
| random | high | H3 | 154.379 | 477.803 | 20000 | 0 | 12.8 | 7.42498 |
| random | low | H0 | 110.134 | 310.434 | 20000 | 0 | 0 | 0.347988 |
| random | low | H1 | 111.155 | 315.302 | 20000 | 0 | 0 | 0.347798 |
| random | low | H2 | 116.833 | 340.596 | 20000 | 0 | 0 | 0.347213 |
| random | low | H3 | 143.566 | 473.95 | 20000 | 0 | 0 | 0.345113 |
| random | medium | H0 | 113.091 | 314.567 | 20000 | 0 | 4.05 | 8.923 |
| random | medium | H1 | 113.653 | 317.73 | 20000 | 0 | 4.35 | 8.70129 |
| random | medium | H2 | 116.847 | 336.645 | 20000 | 0 | 4.3 | 8.28288 |
| random | medium | H3 | 127.909 | 418.627 | 20000 | 0 | 4.65 | 6.76532 |
| random | near_saturation | H0 | 221.965 | 548.428 | 19607.1 | 392.9 | 20 | 10.1875 |
| random | near_saturation | H1 | 222.744 | 552.993 | 19612.2 | 387.75 | 20 | 9.90197 |
| random | near_saturation | H2 | 227.668 | 595.539 | 19567.6 | 432.4 | 20 | 8.71804 |
| random | near_saturation | H3 | 248.743 | 787.767 | 19521.4 | 478.6 | 20 | 6.54682 |
| spread | high | H0 | 139.939 | 357.587 | 20000 | 0 | 11.85 | 10.687 |
| spread | high | H1 | 140.522 | 362.294 | 20000 | 0 | 12.4 | 10.3263 |
| spread | high | H2 | 143.598 | 385.572 | 20000 | 0 | 12.9 | 9.53091 |
| spread | high | H3 | 155.607 | 496.682 | 20000 | 0 | 12.9 | 7.42439 |
| spread | low | H0 | 110.065 | 310.375 | 20000 | 0 | 0.3 | 0.347988 |
| spread | low | H1 | 111.008 | 314.409 | 20000 | 0 | 0.35 | 0.347808 |
| spread | low | H2 | 116.542 | 339.828 | 20000 | 0 | 0.35 | 0.34726 |
| spread | low | H3 | 142.738 | 471.427 | 20000 | 0 | 0.45 | 0.345218 |
| spread | medium | H0 | 113.545 | 316.055 | 20000 | 0 | 5 | 8.92839 |
| spread | medium | H1 | 114.054 | 318.697 | 20000 | 0 | 4.8 | 8.76039 |
| spread | medium | H2 | 116.778 | 336.41 | 20000 | 0 | 5.05 | 8.10805 |
| spread | medium | H3 | 127.422 | 418.982 | 20000 | 0 | 5.3 | 6.85928 |
| spread | near_saturation | H0 | 221.052 | 544.826 | 19527.4 | 472.6 | 20 | 9.97864 |
| spread | near_saturation | H1 | 222.459 | 554.16 | 19548.7 | 451.3 | 20 | 9.60022 |
| spread | near_saturation | H2 | 227.388 | 597.727 | 19536.7 | 463.3 | 20 | 8.70973 |
| spread | near_saturation | H3 | 250.564 | 818.055 | 19478.5 | 521.45 | 20 | 6.38784 |

## F. Paired contrasts

`e2/paired_differences.csv` separately reports Hx(seed)−H0(seed), grouped by scheduler/load/H, with mean, sample SD, median and 95% Student-t intervals. Raw per-seed rows remain in `e2/raw.csv`.

## G. DESCRIPTIVE scheduler ordering

`e2/descriptive_rankings.csv` reports mean-latency and p95 ordering for every load/H, including changes from H0 and from the preceding H level. Exact ties use `=`; small differences are not treated as statistical evidence. No ordering is produced for incomplete groups.

## Measurement, inference and reproduction

Baseline: released Case Study B1 zero-attack-intensity condition. 512 workers, 200 tenants × 20 functions, 20,000 arrivals, exponential reference service mean 100, batch 5,000, step 5, cold/warm delays 10/1 (runner constants, absent from base config), idle timeout 60, queue capacity 20, no prewarming. The attack wrapper remains enabled at zero intensity. Only rate changes in 4A, and only factors change within each seed/scheduler/load E2 comparison.

Seeds are exactly 1..20, matching the released methodology. Scheduler uses seed; workload uses seed+1; the inert attack wrapper uses seed+2. Canonical full-precision actual submitted invocation inputs are hashed and checked across all scheduler/H combinations at each load/seed. Raw metrics include engine horizon, observed completion horizon, subprocess runtime, per-class execution counts/occupancy, and time-weighted queue occupancy. Occupancy is simulated concurrent invocation count per worker, not measured CPU utilization. Per-worker placement counts and class factors are retained in workers.csv. Queue area is integrated from existing queue/dequeue events; queues must drain. No production instrumentation or scheduler was changed.

Latency covers completions only; report drops and completed counts alongside it. P95 uses floor(0.95*(n−1)), as in Kumo. Throughput=completed/(last completion−first arrival), excluding idle cooling. Statistical summaries use sample SD and t(0.975,19)=2.093024054408263, CI=mean ± t*SD/sqrt(20). Incomplete groups get no CI. Paired differences use the same seed. No significance test or multiple-comparison inference is claimed. Runtime is nondeterministic and excluded from repeatability equality checks.

One-command reproduction: `bash experiments/run_constant_capability_heterogeneity.sh --output /path/to/new-directory`. Existing phase directories are refused. `--phase load`, `smoke`, and `matrix` allow explicit gates; default `all` runs them sequentially and prints load/smoke evidence before the full matrix. Sources for each executed phase are snapshotted with hashes. The production build and all 15 standalone tests run before characterization and again before smoke. Existing registry comment warnings, the documented engine lifetime issue and B1 function-ID overlap remain unchanged. E1 outputs and sources are retained. Compression changes only observer artifacts; hashes refer to uncompressed evidence.

## H. Research interpretation

**VERIFIED OBSERVATIONS:** See empirical load regions, raw rows, aggregate contrasts and descriptive orderings. Report failures and drops separately; a dropped invocation is an observed system outcome, not automatically a failed simulator run.

**INTERPRETATION:** E1 reduced mean factor while increasing heterogeneity. E2 keeps nominal mean factor at 1.0. This controls arithmetic mean service rate, not realized performance or mean execution time: averaging reciprocals is nonlinear, so balanced rates alone do not force unchanged latency. Placement, queueing, cold/warm starts and admitted work can also change.

**NOT YET ESTABLISHED:** Real-hardware fidelity, calibrated real CPU performance, formal statistical significance, universal scheduler superiority, and generalization beyond this finite 20,000-arrival workload. Completion-only latency may improve through dropping harder work; always assess it with completion/drop counts. Descriptive order changes are not evidence of significant superiority.
