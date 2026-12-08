# Stage 3 processing-heterogeneity experiment record

Base revision: `d506d2189bf2e726ef86d273705253bc9bf2c013` plus the recorded Stage 1/2 working-tree changes.

## Design and seed methodology

4 existing schedulers × 4 processing levels × seeds 1..20 = 320 planned runs. Seeds 1..20 match the released case-study sweep; all comparisons use the same seed. No seeds are replaced. Levels H0/H1/H2/H3 use alternate factors 1.0/0.90/0.75/0.50. Workers 0..255 are alternate; 256..511 retain factor 1.0. CPU/memory/storage remain homogeneous at 1 core / 4096 MB / 200 MB.

The selected workload is Case Study B1's published zero-attack-intensity condition: Poisson arrivals at 0.35, 20,000 base invocations, 200 tenants × 20 functions, batches of 5,000, time step 5, exponential service mean 100 (fixed 20 inactive), queue capacity 20, idle timeout 60, and no prewarming. Cold/warm delays 10/1 and function resources 0.2 cores / 64 MB / 5 MB come from ExperimentRunner, not its config. The attack wrapper remains enabled at intensity zero and generates no attacks.

## Smoke gate and full status

Expected: 320; recorded: 320; successful: 320; failed: 0.

| Smoke | Mean latency | p95 latency | Completed | Dropped | Alternate executions | Normal executions |
| --- | --- | --- | --- | --- | --- | --- |
| H0 | 110.30089440911694 | 311.63111423511145 | 20000 | 0 | 9773 | 10227 |
| H3 | 159.15890830537847 | 485.9374880420037 | 20000 | 0 | 9772 | 10228 |

The random/seed-1 H0 run was compared with the actual original d506d21 ExperimentRunner, compiled separately. All normalized trace events, including placements, starts, executions, completions, queueing, and cooling, match exactly. Only Stage 2's three extra execute fields are excluded from that comparison. Both worker classes must execute invocations in H0 and H3 before proceeding.

## Descriptive aggregate results

Values below are means across seeds, in simulator time units. Full sample standard deviations, medians and 95% confidence intervals are in aggregated.csv.

| Scheduler | Level | n | Mean latency | p95 latency | Completed | Dropped | Max queue | Throughput |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| helper | H0 | 20 | 110.065 | 310.374 | 20000 | 0 | 0 | 0.347988 |
| helper | H1 | 20 | 115.648 | 327.315 | 20000 | 0 | 0 | 0.347803 |
| helper | H2 | 20 | 126.818 | 363.523 | 20000 | 0 | 0 | 0.347282 |
| helper | H3 | 20 | 160.228 | 487.78 | 20000 | 0 | 0 | 0.345372 |
| openwhisk | H0 | 20 | 110.065 | 310.374 | 20000 | 0 | 0.05 | 0.347988 |
| openwhisk | H1 | 20 | 115.76 | 328.09 | 20000 | 0 | 0.05 | 0.34788 |
| openwhisk | H2 | 20 | 127.149 | 365.761 | 20000 | 0 | 0.05 | 0.347545 |
| openwhisk | H3 | 20 | 161.316 | 492.855 | 20000 | 0 | 0.15 | 0.345954 |
| random | H0 | 20 | 110.134 | 310.434 | 20000 | 0 | 0 | 0.347988 |
| random | H1 | 20 | 115.702 | 327.743 | 20000 | 0 | 0 | 0.347739 |
| random | H2 | 20 | 126.838 | 364.54 | 20000 | 0 | 0 | 0.347171 |
| random | H3 | 20 | 160.242 | 488.977 | 20000 | 0 | 0 | 0.345113 |
| spread | H0 | 20 | 110.065 | 310.375 | 20000 | 0 | 0.3 | 0.347988 |
| spread | H1 | 20 | 115.593 | 327.388 | 20000 | 0 | 0.4 | 0.347751 |
| spread | H2 | 20 | 126.642 | 363.499 | 20000 | 0 | 0.45 | 0.347206 |
| spread | H3 | 20 | 159.641 | 487.125 | 20000 | 0 | 0.5 | 0.345245 |

## Pairing, measurement and statistical method

RecordingWorkload writes the actual invocation objects returned by the unchanged generator immediately before they are enqueued: IDs, function/tenant/user, arrival, reference service time, batch time and label. SHA-256 of this full-precision canonical CSV must match for every level and scheduler at a given seed; per-run configs must differ only in scheduler, seed and alternate factor. Traces independently verify each placement against these inputs and every executed reference service time. This verifies actual inputs, not merely equal RNG seeds.

Mean and p95 latencies cover completed invocations only; drops and completions are reported separately and conservation is checked. p95 uses Kumo's floor(0.95*(n-1)) order statistic across all completions (not an average of tenant percentiles). Throughput = completed / (last completion - first arrival), excluding idle-cooling tail events. Max queue length is the engine's existing max_q_seen_ metric, checked against traces; mean queue occupancy is not exposed and is not invented. workers.csv retains all 512 per-worker placement counts per run. Logger precision is set to 17 digits only by the research driver.

Each reported CI is a two-sided Student-t interval for the across-seed mean: mean ± 2.093024054408263 × sample SD / sqrt(20), df=19. These assume independent seed replicates and approximate suitability of a t interval. The aggregate CSV also reports within-seed Hk−H0 differences with the same descriptive summaries. Incomplete groups retain their actual n and receive no CI. Zero-count CIs may degenerate to zero; this does not establish a population drop rate of zero. No significance tests, multiplicity correction, or scheduler ranking claim is made.

## Reproduction, source scope and limitations

Run `bash experiments/run_processing_heterogeneity_sweep.sh` from the repository root. It force-builds production Kumo, executes all 15 standalone tests, builds the observer and original reference, gates on smoke checks, runs the complete matrix, and aggregates it. Python uses only the standard library; C++17 follows the repository conventions. An existing output directory is refused; use `--output /path/to/new-directory` for a fresh repetition. `--jobs` controls only independent run processes, not seeds or the matrix.

Reaggregate with `python3 experiments/aggregate_processing_heterogeneity.py experiments/results/processing_heterogeneity/raw.csv experiments/results/processing_heterogeneity/aggregated.csv`. Raw rows are written once per attempted run; errors/logs are retained. Completed smoke runs are included once in the 320-run matrix. Gzipped inputs and traces are retained per run. metadata.json and source_manifest.json record revision, commands, compiler, source hashes and design; validation/ retains build/test logs.

No production files are changed by Stage 3. The standalone driver's platform setup mirrors the selected production-runner path and rejects unsupported designs; the original-runner trace gate checks that mirror for the smoke configuration. A future production setup change requires rechecking this driver. The existing B1 attacker function ID 20 overlaps a normal function; its profile replacement is preserved even though attack intensity is zero. The pre-existing engine lifetime issue documented in Stage 1 and registry nested-comment warning are not repaired. Normal-build regressions do not establish memory safety. Standard-library RNG distribution/hash implementations may differ across toolchains, so cross-platform bitwise reproducibility is not assumed.

## Research interpretation

**Observed:** The tables and paired-delta columns describe measured changes under the fixed synthetic workload and factor levels, preserving every seed and outcome. Read actual completion/drop counts alongside latency; no scheduler is declared a winner.

**Interpretation:** Differences quantify sensitivity to the normalized processing abstraction in this condition. Longer service can also change placement, warm/cold starts and queueing; this is expected downstream behavior with unchanged algorithms. A numerical effect is not by itself a domain-specific threshold of materiality.

**Not yet established:** Real-hardware fidelity or improved accuracy; calibration of any factor to real CPUs; statistical significance; stable scheduler rankings; generalization to other load intensities, worker counts, or workload distributions.
