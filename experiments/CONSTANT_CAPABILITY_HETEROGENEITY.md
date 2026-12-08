# Stage 4 / Experiment E2: constant nominal processing capability

E1 remains unchanged in [the Stage 3 directory](results/processing_heterogeneity/).
E2 is separate in [constant_capability_heterogeneity](results/constant_capability_heterogeneity/).
Raw data are not merged. E2 raw rows include an explicit experiment type.

The base is `d506d2189bf2e726ef86d273705253bc9bf2c013` with the existing Stage 1/2
changes. Stage 4 adds experiment infrastructure only. Schedulers and production
execution behavior remain unchanged.

## Run and inspect

From the repository root, run the complete gated experiment in a fresh directory:

```sh
bash experiments/run_constant_capability_heterogeneity.sh --output /tmp/kumo-e2-repeat
```

The output directory must not contain existing phase directories. The default
output root is `experiments/results/constant_capability_heterogeneity`; it now
contains this experiment's evidence. `--jobs` changes process concurrency only.
No option reduces the seed list or scheduler/heterogeneity matrix.

The phases executed for this study were:

```sh
bash experiments/run_constant_capability_heterogeneity.sh --phase load
bash experiments/run_constant_capability_heterogeneity.sh --phase smoke
bash experiments/run_constant_capability_heterogeneity.sh --phase matrix
```

Stage 4A results and selection evidence were reported in the chat before smoke.
Smoke results were reported before the full E2 matrix. The default `all` phase
prints the same evidence in that order and enforces both gates automatically.
Failed runs remain in raw CSVs and logs. Existing outputs are not overwritten.

Read the [generated methodology/results record](results/constant_capability_heterogeneity/EXPERIMENT.md),
which includes all load-characterization and scheduler/load/H aggregate rows.
Key machine-readable outputs are:

- [Stage 4A raw](results/constant_capability_heterogeneity/load_characterization/raw.csv)
  and [aggregates](results/constant_capability_heterogeneity/load_characterization/aggregated.csv).
- [Operating-point gate and evidence](results/constant_capability_heterogeneity/load_characterization/operating_points.json).
- [Smoke raw](results/constant_capability_heterogeneity/smoke/raw.csv)
  and [gate](results/constant_capability_heterogeneity/smoke/gate.json).
- [E2 raw](results/constant_capability_heterogeneity/e2/raw.csv)
  and [aggregates](results/constant_capability_heterogeneity/e2/aggregated.csv).
- [Paired differences](results/constant_capability_heterogeneity/e2/paired_differences.csv).
- [DESCRIPTIVE scheduler orderings](results/constant_capability_heterogeneity/e2/descriptive_rankings.csv).

Reaggregate without rerunning the simulator:

```sh
python3 experiments/aggregate_constant_capability.py experiments/results/constant_capability_heterogeneity/e2/raw.csv /tmp/kumo-e2-reaggregated
```

The shared [config](../configs/research/constant_capability_heterogeneity.cfg)
serves as both the homogeneous load-characterization configuration and E2
template. The runner overrides only arrival rate, scheduler, seed, and the two
factor keys as appropriate to the phase. Generated per-run configs are retained.
The separate C++ observer copies the supported B1 setup and uses the production
registry, workload generators, Engine, and Scenario. It rejects unsupported
resource/worker-split configurations. Changes to production setup require
rechecking this observer. The original E1 driver is retained unchanged.

## Operating-point selection

All eight coarse rates, 0.035, 0.35, 3.5, 7, 14, 21, 28, and 42, used random,
homogeneous factors and all 20 seeds. All 160 succeeded. Repeating seed 1 at
each rate reproduced input/event hashes and all deterministic metrics exactly.
All 80 random H0 E2 runs also reproduced the corresponding Stage 4A input/event
hashes. All 20 original-rate random H0 traces matched E1.

The four selected regions are **low 0.35**, **medium 14**, **high 21**, and
**near saturation 28**. Selection uses only the completed random/H0 data:
retain the original-rate control, find the first coarse rate with drops, then
select the last two drop-free coarse points before it. The code requires
distinct queue and latency evidence, repeatability, no failed characterization
runs, and high-load mean maximum queue exceeding E1's largest observed queue.

This yielded mean run maxima 0, 4.05, 12.5 and 20, respectively. Mean drops were
0, 0, 0 and 392.9. Rate 42 remains in the characterization data: its mean drops
were 3564.85, so the first drop-onset region at 28 was selected for E2 instead
of the more heavily overloaded endpoint. No load was chosen after examining
the E2 scheduler comparisons. Region names are calibrated to random/H0; they
do not imply that every other scheduler or H level is drop-free at that rate.

Throughput uses a finite 20,000-invocation window through the last completion.
It is not an estimate of infinite-horizon sustainable capacity. Queue buildup,
latency and drops support the region labels without assuming CPU utilization.

## Controls, statistics and limits

Every worker retains capacity 1 core / 4096 MB / 200 MB. Functions retain
0.2 cores / 64 MB / 5 MB. Class A is IDs 0..255; class B is 256..511 for every
seed and H level. H0/H1/H2/H3 use factors 1/1, 0.9/1.1, 0.75/1.25, and 0.5/1.5.
The arithmetic mean is programmatically checked as 1.0 in configuration, C++,
and actual worker records. Factors do not depend on core count.

Seeds are exactly 1..20, matching the released case-study methodology; existing
RNG offsets are retained. Actual submitted invocations are recorded before
enqueueing and hashed at full precision. Pairing is checked across all H levels
and schedulers within each load/seed, and generated configs are checked to
differ only in factors within a seed/scheduler/load comparison.

The aggregate CSV reports means, sample SDs, medians and two-sided 95%
Student-t intervals for complete 20-seed groups. Paired differences are computed
within seed before aggregation and written separately. The critical value is
t(0.975,19)=2.093024054408263. Incomplete groups receive no CI. Degenerate zero
drop intervals do not establish a population drop probability of zero. No formal
hypothesis test, significance claim, or universal scheduler ranking is made.
Exact ties in ordering use `=`. Near ties are still only descriptive.

Latency statistics cover completed invocations. Evaluate them with drops and
completion counts; lower conditional latency can accompany more dropped work.
Worker-class execution occupancy means time-averaged concurrent executing
invocations per worker, not physical CPU utilization. Queue occupancy is
time-averaged total waiting invocations, integrated from existing trace events.
Wall-clock subprocess runtime is observer/runtime information, not simulated
application latency or a CPU-performance measurement.

E1 lowered mean processing factor while increasing dispersion. E2 holds the
nominal mean factor constant. Neither controls every realized performance
quantity: `E[1/factor]` is nonlinear, so balanced mean rates do not require equal
mean execution duration for uniformly assigned work. Placement and queueing
can also shift work between classes. This distinction belongs in conclusions.

Known source limitations remain unchanged: the engine lifetime issue documented
in Stage 1, B1's function-ID overlap, and the registry comment warning. A separate
source observation is that `Engine::handle_invocation_start()` uses a returned
worker ID without checking `SchedulingDecision::success`; scheduling-decision
failure counts were not instrumented here. Do not equate observed drops with
measured scheduler rejection counts. No causal attribution to that source path
is made from these data. Normal-build tests do not establish memory safety.

Sources for each phase are snapshotted with hashes; compiled binaries and bulky
per-invocation evidence are ignored by Git but retained locally. The compiler
and Python version are recorded in metadata. Standard-library distributions
and hashing may differ across toolchains; cross-platform bitwise identity is
not assumed. The production build and all 15 standalone tests passed before
Stage 4, in phase validation, and in the final regression pass.

Synthetic processing factors remain normalized experimental service rates.
Real-hardware fidelity, CPU calibration, improved simulator accuracy, formal
significance and universal scheduler superiority are not established.

## Observed E2 outcome summary

All **1,280/1,280 E2 runs succeeded**, with zero simulator/validation failures. Every low, medium and high run completed all 20,000 invocations with zero drops. Near-saturation runs dropped 190–823 invocations per run. Drops are outcomes, not failed runs.

The table compares the H0 and H3 extremes. Full H0/H1/H2/H3 results are in the aggregate CSV and generated record. Latencies are simulator time units, and each value averages 20 seeds. Paired mean-latency differences include descriptive 95% Student-t intervals; no significance test was performed.

| Load | Scheduler | Mean latency H0 → H3 | Mean p95 H0 → H3 | Paired Δ mean latency [95% CI] | Mean drops H0 → H3 |
| --- | --- | --- | --- | --- | --- |
| low | random | 110.13 → 143.57 | 310.43 → 473.95 | 33.43 [33.12, 33.75] | 0.00 → 0.00 |
| low | spread | 110.07 → 142.74 | 310.38 → 471.43 | 32.67 [30.89, 34.46] | 0.00 → 0.00 |
| low | helper | 110.07 → 143.57 | 310.37 → 472.24 | 33.51 [32.92, 34.10] | 0.00 → 0.00 |
| low | openwhisk | 110.07 → 145.02 | 310.37 → 477.87 | 34.96 [34.64, 35.27] | 0.00 → 0.00 |
| medium | random | 113.09 → 127.91 | 314.57 → 418.63 | 14.82 [14.61, 15.03] | 0.00 → 0.00 |
| medium | spread | 113.55 → 127.42 | 316.05 → 418.98 | 13.88 [13.61, 14.14] | 0.00 → 0.00 |
| medium | helper | 111.64 → 122.04 | 313.23 → 400.29 | 10.40 [10.19, 10.60] | 0.00 → 0.00 |
| medium | openwhisk | 111.92 → 127.55 | 313.49 → 420.95 | 15.63 [15.46, 15.80] | 0.00 → 0.00 |
| high | random | 140.87 → 154.38 | 359.49 → 477.80 | 13.51 [13.10, 13.92] | 0.00 → 0.00 |
| high | spread | 139.94 → 155.61 | 357.59 → 496.68 | 15.67 [15.05, 16.29] | 0.00 → 0.00 |
| high | helper | 139.10 → 151.19 | 356.30 → 472.24 | 12.10 [11.70, 12.49] | 0.00 → 0.00 |
| high | openwhisk | 139.07 → 153.39 | 357.37 → 482.53 | 14.33 [13.95, 14.71] | 0.00 → 0.00 |
| near_saturation | random | 221.97 → 248.74 | 548.43 → 787.77 | 26.78 [25.29, 28.26] | 392.90 → 478.60 |
| near_saturation | spread | 221.05 → 250.56 | 544.83 → 818.06 | 29.51 [27.97, 31.06] | 472.60 → 521.45 |
| near_saturation | helper | 220.04 → 244.87 | 544.33 → 782.44 | 24.83 [23.17, 26.49] | 439.70 → 523.35 |
| near_saturation | openwhisk | 219.64 → 246.37 | 545.17 → 788.65 | 26.73 [25.11, 28.35] | 466.25 → 525.95 |

### DESCRIPTIVE ordering by load and heterogeneity

Lower observed across-seed latency appears first. R=random, S=spread, H=helper, O=openwhisk. Exact ties use `=`. Several H0 differences are extremely small; these orderings are not tests of reliable superiority.

| Load | Metric | H0 | H1 | H2 | H3 |
| --- | --- | --- | --- | --- | --- |
| low | mean_latency | H < O < S < R | S < H < R < O | S < R < H < O | S < R < H < O |
| low | p95_latency | H = O < S < R | S < H < R < O | S < R < H < O | S < H < R < O |
| medium | mean_latency | H < O < R < S | H < O < R < S | H < O < S < R | H < S < O < R |
| medium | p95_latency | H < O < R < S | H < O < R < S | H < O < S < R | H < R < S < O |
| high | mean_latency | O < H < S < R | H < O < S < R | H < O < S < R | H < O < R < S |
| high | p95_latency | H < O < S < R | H < O < S < R | H < O < R < S | H < R < O < S |
| near_saturation | mean_latency | O < H < S < R | O < H < S < R | O < H < S < R | H < O < R < S |
| near_saturation | p95_latency | H < S < O < R | O < H < R < S | H < O < R < S | H < R < O < S |

**Verified observations:** H3 descriptive orderings differ from H0 for both metrics at each selected load. H1/H2 behavior varies by load, including unchanged mean-latency ordering near saturation. All paired workloads and nominal-rate controls passed.

**Interpretation:** The evaluated abstraction affects absolute outcomes and descriptive relative scheduler differences in this experiment, even at constant nominal mean rate. This does not identify a universally superior scheduler or a practical threshold of materiality.

**Not yet established:** Statistically reliable ranking reversals, real-hardware fidelity, calibrated CPU performance, improved simulator accuracy, or generalization to other workloads and steady-state regimes.
