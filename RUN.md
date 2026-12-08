# Build, test, and reproduce

Run commands from the repository root in a Git clone. The original comparison runner compiles against the bundled `upstream/d506d2189bf2e726ef86d273705253bc9bf2c013/src/` snapshot, verified by `upstream/BASELINE.json`. No upstream commit history or network download is required for that reference. Git is still used to record current revision and source-diff metadata.

## Dependencies

- macOS or Linux, C++17 compiler available as `g++`, Make, Git and Bash.
- Python 3.9+; Stage 3–4 scripts and submission checks use only the standard library.
- The optional upstream plotting suite needs `numpy`, `pandas`, and `matplotlib` from `requirements.txt`.
- Tested on macOS 27.2.1 arm64, Apple clang 21.0.0 (`g++`), Python 3.14.6. Linux and other compiler versions were not tested in this audit.

## Build and run an example — tested

```sh
make -B
mkdir -p results
./kumo_experiment configs/example.cfg
```

The executable is `kumo_experiment`. The example appends a result row to `results/spread_attack.csv`. Create output directories before running configurations. Use `make -B` after header changes: the original Makefile does not track header dependencies. Most experiment scripts invoke `g++` directly, so overriding Make's `CXX` alone does not change their compiler.

To inspect the processing-factor configuration, see `configs/hetero_example.cfg` and the research configurations. Both factors default to 1.0. `hetero.small_processing_factor` is an absolute factor, not a multiplier. Set CPU and memory scales to 1.0 to vary processing capability alone.

## Check the included results — tested

```sh
python3 submission/verify_results.py
```

Checks the 320 Stage 3, 160 characterization, four smoke, and 1,280 E2 records; complete main matrices; invocation conservation; paired workload hashes; both worker classes; final source manifests; and historical CSV hashes. It recomputes all bundled aggregate, paired-difference, and descriptive-ranking CSVs in a temporary directory and requires byte-for-byte agreement. It does not reconstruct every invocation from the omitted traces.

## Build regressions and run fresh smoke cases — tested

```sh
python3 submission/smoke.py --output ../fresh-smoke
```

Use a new output directory each time. This submission-only wrapper calls the research helpers with the documented baseline-source loading adaptation. It builds production Kumo, all 15 existing C++ tests, both research drivers, and the original reference runner. It then executes ten fresh cases: Stage 3 random/seed 1 at H0/H3, and Stage 4 random/seed 1 at H0/H3 for each of the four loads. It compares fresh input/trace hashes and deterministic metrics with the included historical rows and checks the Stage 3 H0 trace against the original runner.

Logs, traces, per-run inputs, and `smoke_results.csv` go under the selected output directory; compiled drivers go to ignored `experiments/.build/`. Historical hash equality was verified on the tested Apple toolchain. Other C++ standard libraries can generate different random sequences; a mismatch must be examined rather than silently accepted.

For individual Stage 1/2 tests after the wrapper builds them:

```sh
experiments/.build/test_execution_duration_baseline ../fresh-smoke/baseline
experiments/.build/test_processing_factor ../fresh-smoke/processing
```

These invocations use the same binaries and trace-prefix argument convention exercised by the wrapper. Some inherited tests only print observations; successful exit is not comprehensive correctness coverage.

## Full Stage 3–4 experiment reproduction

These commands are the existing full harness interfaces. Their builds, tests, drivers, aggregation, and representative cases were checked during this audit; the complete matrices were not rerun for submission. Historical full-run results are included separately.

```sh
mkdir -p reproduction
bash experiments/run_processing_heterogeneity_sweep.sh --output reproduction/stage3 --jobs 4
bash experiments/run_constant_capability_heterogeneity.sh --output reproduction/stage4 --jobs 4
```

Run these sequentially because they share `experiments/.build/`. `--jobs` changes concurrency, not seeds or matrix size. Existing output directories/phases are refused. Keep at least the space occupied by the original evidence (about 5.5 GB), plus headroom for temporary uncompressed files. Full runtime was not measured in this audit.

- Stage 3: 320 cases; `raw.csv`, `aggregated.csv`, `EXPERIMENT.md`, provenance, validation logs, and `runs/` under `reproduction/stage3/`.
- Stage 4: 160 characterization cases and eight repeatability checks, four smoke cases, then 1,280 E2 cases. Outputs are under `reproduction/stage4/{load_characterization,smoke,e2}/`, with a top-level experiment report.
- Each `runs/` directory retains generated configs, compressed invocation inputs and event traces, worker/engine CSVs, and logs.
- Stage 4's operating-point gate reads the bundled Stage 3 `experiments/results/processing_heterogeneity/audit.json`. The unchanged Stage 3 harness does not regenerate that historical audit file. A new Stage 3 `--output` path is not automatically substituted into the Stage 4 gate. This dependency is preserved and disclosed.
- Run all Stage 4 phases on the same source revision. Do not resume using bundled historical phase patches after committing new changes; their Git-diff context predates this submission commit.

To run Stage 4 in separate phases, use one new output root and execute `--phase load`, `--phase smoke`, and `--phase matrix` in that order, each with `--output reproduction/stage4 --jobs 4`.

Standalone reaggregation, without simulation:

```sh
mkdir -p reproduction/summaries
python3 experiments/aggregate_processing_heterogeneity.py experiments/results/processing_heterogeneity/raw.csv reproduction/summaries/stage3.csv
python3 experiments/aggregate_constant_capability.py experiments/results/constant_capability_heterogeneity/e2/raw.csv reproduction/summaries/stage4
```

## Memory-safety diagnostic — known failure

```sh
mkdir -p reproduction/sanitizer
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -I./src tests/test_execution_duration_baseline.cpp -o reproduction/sanitizer/baseline
reproduction/sanitizer/baseline reproduction/sanitizer/baseline
```

Equivalent commands were executed during the audit. Compilation succeeds; execution aborts with a heap-use-after-free when the completion path reads an invocation ID after erasing its owning map entry. The upstream baseline fails the same diagnostic. This is preserved, not repaired. Normal builds passing does not establish memory safety.

## Original Kumo paper artifact — separate, not rerun

The retained `ARTIFACT.md`, `artifacts_reproduce.sh`, configurations, and plot scripts describe the original Kumo paper, not this Stage 1–4 study. To attempt that suite:

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
make -B
make reproduce
```

Expected outputs are in `results/`, `figs/`, and `logs/`. These plotting dependencies were not installed and the full upstream artifact suite was not run in this audit. The historical artifact document abbreviates configuration filenames; the actual script discovers `configs/case_study*_config.cfg`.
