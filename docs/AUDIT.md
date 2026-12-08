# Submission audit — 8 December 2026

## Source and scope

Audited the actual local `kumo` checkout based on `d506d2189bf2e726ef86d273705253bc9bf2c013`, branch `main`, with `origin` pointing to the public `shubhsudan/kumo` fork. A separate submission checkout was used for all builds and generated evidence. The original checkout and existing remote were not changed.

Five tracked files differ from the baseline: four production headers and comments in `configs/hetero_example.cfg` (51 insertions, six deletions). The headers add factor storage and validation, config parsing, runner wiring, and `service_time / processing_factor` completion scheduling. Stage 1/2 add two C++ tests and reports; Stage 3/4 add two research configs, drivers, Python/shell orchestration, aggregation, and evidence. Stage 5 analysis material exists locally but is excluded.

All retained original files were compared byte-for-byte with the working project. Simulator source is unchanged. The final Stage 3 and E2 manifests match the historical implementation; the reference-loader packaging adaptation is separately recorded and verified. Earlier Stage 4 source snapshots differ because orchestration/gates, exact-tie presentation, and compression evolved during the study; those snapshots and manifests are preserved explicitly.

## Build and regression checks

Test environment: macOS 27.2.1 arm64, Apple clang 21.0.0, Python 3.14.6.

| Check executed | Actual outcome |
| --- | --- |
| Forced production build (`make -B`) | PASS |
| All 15 existing standalone C++ tests, compiled with `g++ -std=c++17 -O2 -I./src` and executed | 15/15 PASS |
| Stage 3 driver, Stage 4 driver, and original revision reference runner | All built; registry check passed |
| `./kumo_experiment configs/example.cfg` | Exit 0; one data row in `results/spread_attack.csv` |
| Current experiment, submission, and plotting Python syntax | 11 files parsed successfully |
| Three shell scripts (`bash -n`) and both experiment CLI help commands | PASS |
| AddressSanitizer + UndefinedBehaviorSanitizer baseline test against extension | **FAIL: heap-use-after-free; SIGABRT** |
| Same sanitizer test against original upstream revision | **FAIL: same lifetime defect; SIGABRT** |

The sanitizer finds an actual invalid read through `Invocation::id()` after `Engine::handle_invocation_complete()` erases the owning `inv_map_` entry. Similar source patterns exist in other paths. The issue was not repaired. Normal regression success does not establish memory safety; several inherited tests are print-only checks.

## Result checks

`submission/verify_results.py` passed for 320 Stage 3 rows, 160 characterization rows, four historical smoke rows, and 1,280 E2 rows. Every recorded status is `ok`; both main matrices have the exact scheduler/level/seed coverage. Invocation conservation, input-pairing hashes, use of both worker classes, nominal Stage 4 factor means, final source manifests, and recorded raw/aggregate SHA-256 hashes passed. All bundled aggregate, paired-difference, and descriptive-ranking CSVs were recomputed byte-for-byte from their per-run CSVs.

`submission/smoke.py --output ../fresh-smoke` completed successfully. Ten fresh runs matched the historical input hashes, trace hashes, and checked deterministic metrics: Stage 3 H0/H3, plus Stage 4 H0/H3 at low, medium, high, and near-saturation load, all with random/seed 1. The Stage 3 H0 normalized trace also matched the original upstream runner. These checks cover 200,000 fresh arrivals; the near-saturation cases include actual dropped invocations.

Compact current evidence is in `submission/validation/`. Historical `audit.json`, reports, and metadata remain labeled by their original phase; their claims about full trace checks are not presented as a new complete trace audit.

## Known limitations

- The complete 320/1,280 matrices, full historical traces, and upstream paper artifact suite were not rerun end-to-end for submission. Ten fresh cases and complete per-run CSV reaggregation were checked.
- The engine uses `SchedulingDecision.worker_id` without checking `success`. Rejection counts were not instrumented; drops must not be equated with scheduler rejection counts.
- B1's attacker function ID overlaps an ordinary function ID even at zero attack intensity. The inherited behavior is preserved.
- The nested-comment compiler warning in `src/scheduler/registry.hpp` and incomplete Makefile header dependencies remain.
- Processing factors are synthetic rates. Holding their arithmetic mean constant does not hold mean reciprocal duration constant. Latencies are conditional on completion and must be read with drops. Descriptive scheduler orderings do not establish statistically reliable superiority.
- Cross-platform bitwise random-distribution/hash equality and hardware fidelity are unverified. No Stage 5 code or experiments are included.
- Full reproduction uses a Git checkout and a bundled baseline source snapshot; upstream commit history is not needed. Stage 4 retains its dependency on the bundled historical Stage 3 queue audit, as explained in `RUN.md`.

## Publication review

The included text/data files were checked for common credential formats, private keys, credential assignments, private home-directory paths, email addresses, unexpected binaries, symlinks, and irrelevant files. No credentials or unrelated private data were found in the selected tree. This is a scoped review, not a guarantee that every possible secret pattern can be detected. Original license bytes and attribution are preserved. The upstream parent and exact base commit were verified through GitHub.

The repository now begins with a fresh commit under Shubh Sudan. The reference-runner check uses bundled upstream source, not inherited commits. Original local Git settings, generated files, large traces, and unrelated sibling directories are excluded. Publication and fresh-clone verification are recorded separately in the final local publication report.
