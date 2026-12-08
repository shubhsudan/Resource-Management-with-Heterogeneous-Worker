# Stage 3: processing-heterogeneity sensitivity study

Run the entire experiment from the repository root with:

```sh
bash experiments/run_processing_heterogeneity_sweep.sh
```

That command was executed successfully: **320 expected, 320 successful, zero
failed runs**. It builds production Kumo, runs all 15 standalone tests (Stage 1,
Stage 2, and 13 original regressions), checks the registry, validates H0/H3 smoke
runs, executes the complete matrix, and aggregates the results. An initial
build/regression run was also completed before implementing the harness. No
production files were changed during Stage 3.

Existing outputs are protected from overwriting. For a fresh repetition, supply
`--output` with a new directory, optionally followed by `--jobs N`. The matrix
and seed list cannot be reduced through command-line options. The default is
four independent run processes. Python dependencies are standard-library only;
the driver uses the repository's C++17 conventions.

## Design and evidence

The [dedicated config](../configs/research/processing_heterogeneity.cfg) preserves
the released Case Study B1 zero-attack-intensity condition. The selected zero
intensity is one of the original case study's released sweep values, rather
than a newly invented workload distribution. The four scheduler names are
`random`, `spread`, `helper`, and `openwhisk`; all are checked against the actual
registry before experiments. No scheduler is changed or substituted.

Seeds are exactly **1..20**, matching the released case-study methodology.
The production seed offsets are retained: scheduler RNG uses the configured
seed, Poisson workload RNG uses seed+1, and the attack wrapper uses seed+2.
The latter generates no attacker invocations in this selected condition.

All 512 workers retain 1 core, 4096 MB memory, and 200 MB storage. Worker IDs
0..255 are alternate workers and IDs 256..511 are normal workers. H0/H1/H2/H3
assign alternate factors 1.0/0.90/0.75/0.50, while normal factors remain 1.0.
All other workload, resource, queue, and container parameters remain fixed.

The research-only C++ driver observes the actual invocations submitted to the
unchanged production Engine through the unchanged Scenario. It records complete
workload inputs and existing event traces at 17-digit precision. SHA-256 checks
found **20 distinct workload fingerprints, exactly one per seed**, each shared
by all 16 scheduler/level combinations. Every run exercised both worker classes.

The H0 random/seed-1 trace matches the original `d506d21` production
ExperimentRunner exactly after excluding only Stage 2's added execute fields.
Both reference and experimental traces use full timestamp precision. This
checks the driver's setup against the actual original runner, rather than
assuming its copied setup is equivalent.

## Measured results

The [generated experiment record](results/processing_heterogeneity/EXPERIMENT.md)
contains all 16 scheduler/level summaries, detailed smoke results, measurement
definitions, statistical assumptions, provenance, and known source limitations.

- [Raw results](results/processing_heterogeneity/raw.csv): 320 rows, one per run.
- [Aggregated results](results/processing_heterogeneity/aggregated.csv): 16 rows,
  with across-seed means, sample SDs, medians, and 95% Student-t confidence
  intervals, plus within-seed differences from H0.
- [Source manifest](results/processing_heterogeneity/source_manifest.json) and
  [metadata](results/processing_heterogeneity/metadata.json): source hashes,
  compiler, revision, command, and design.

Across the 20 seeds, H3 versus H0 increased aggregate mean latency by
45.04%–46.56%, and the average per-run p95 by 56.95%–58.79%, depending on the
scheduler. These percentages are ratios of the corresponding across-seed means.
Every run completed all 20,000 invocations and dropped zero. The maximum queue
length observed anywhere was 2, against a capacity of 20. In this condition,
completion/drop counts do not distinguish the schedulers, while latency is
sensitive to the processing-factor setting. No scheduler winner is inferred.

The CI method is `mean ± t(0.975,19) * sample_SD / sqrt(20)`, with critical value
2.093024054408263, applied to independent seed replicates. Paired-difference
summaries first subtract the same seed's H0 value. These are descriptive
intervals, not a claim of statistical significance or a test of scheduler
superiority. No intervals are fabricated for incomplete groups.

Recompute summaries from the preserved raw CSV with:

```sh
python3 experiments/aggregate_processing_heterogeneity.py experiments/results/processing_heterogeneity/raw.csv experiments/results/processing_heterogeneity/aggregated.csv
```

Per-run configs, full recorded inputs, gzipped traces, engine summaries,
512-worker placement counts, and logs are retained locally under
`results/processing_heterogeneity/runs/`. Bulky per-invocation evidence and
compiled binaries are ignored by Git; summary CSVs, provenance and documentation
are not. Rerunning the scripts recreates the ignored evidence.

## Interpretation and limits

**Observed:** Measured mean and p95 latency increase across these synthetic
factor levels; all tested runs retain full completion and zero drops. The
paired input audit, exact original H0 trace check, and unchanged production
source diff passed. Aggregation was separately checked with known means,
standard deviations, incomplete groups and constant paired differences.

**Interpretation:** This establishes sensitivity of the measured latency
outcomes under the selected existing workload. It does not assign a practical
threshold of materiality. This sweep also lowers the worker population's mean
processing factor as heterogeneity increases: it is **not a mean-preserving
dispersion experiment**. It cannot separate the effect of dispersion alone from
the reduced average processing capability. Limited queueing and zero drops
also restrict conclusions about congested regimes.

**Not yet established:** Improved real-hardware fidelity, calibrated CPU
performance, statistical significance, robust scheduler rankings, and
generalization across load levels or workload distributions. Factors are
synthetic normalization values. Existing registry warnings, the engine lifetime
issue documented in Stage 1, and the B1 function-ID overlap are preserved and
described in the generated record. No source bug was repaired for this study.
