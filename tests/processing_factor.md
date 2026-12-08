# Stage 2: normalized worker processing factors

## 1. Source changes

Base repository: `shubhsudan/kumo`, commit
`d506d2189bf2e726ef86d273705253bc9bf2c013`, with the Stage 1 additions retained.

Inspected the worker/function models, engine, config/parser, experiment runner,
heterogeneity example, Stage 1 test, and existing scheduler/engine tests before
editing. The pre-edit report was provided in the chat.

| File | Change and reason | Production effect |
| --- | --- | --- |
| `src/model/platform_state.hpp` | Append `WorkerView::processing_factor = 1.0`; allow `add_worker(capacity, factor)` and reject nonfinite/nonpositive factors before insertion. | Workers can carry explicitly configured processing capability. Existing one-argument calls default to 1.0. |
| `src/config/experiment_config.hpp` | Add and parse `worker.processing_factor` and `hetero.small_processing_factor`, defaulting to 1.0; validate both. | Opt-in configuration and clear invalid-factor errors. |
| `src/core/experiment_runner.hpp` | Validate programmatic configs and pass the selected class's absolute factor to worker creation. | Explicit factors reach workers independently of CPU/memory scaling. |
| `src/core/engine.hpp` | At actual execution, validate the selected worker's factor and derive `effective_service_time = inv.service_time() / w.processing_factor`; schedule completion using that value. Append reference/factor/effective duration to the existing execute trace. | Explicit nonunit factors change execution duration. The stored invocation service time is not mutated. |
| `configs/hetero_example.cfg` | Add commented examples explaining independent factors. | None; active settings are unchanged. |
| `tests/test_processing_factor.cpp` | Add deterministic execution, config-to-runner integration, and invalid-input tests. | Testing only. |
| `tests/processing_factor.md` | Record design, measured results, commands, and limits. | Documentation only. |

`src/model/app.hpp`, all scheduler algorithms, admission/resource checks,
workload distributions, metrics, and cold/warm delays are unchanged. The Stage 1
test and its historical report are unchanged.

Factors are finite and strictly positive. Validation also occurs at execution
because `mutable_worker()` permits direct changes after worker creation.

Configuration semantics:

```ini
worker.processing_factor=1.0
hetero.enabled=1
hetero.small_frac=0.5
hetero.small_processing_factor=0.5
```

Normal workers use `worker.processing_factor`. When heterogeneity is enabled,
the first `round(hetero.small_frac * num_workers)` workers use the absolute
`hetero.small_processing_factor` instead. This is not a multiplier of the normal
factor. Each key independently defaults to 1.0. When heterogeneity is disabled,
all workers use the normal factor. Factors are validated even for unused classes.

CPU/memory scaling remains separate. To vary processing factors while keeping
capacities identical, set both `hetero.small_cpu_scale` and
`hetero.small_mem_scale` to 1.0. No factor is derived from cores, memory, storage,
or active invocation count.

## 2. Backward compatibility

For factor 1.0, the completion calculation is execution start plus the original
reference service time divided by 1.0. Existing config files and worker creation
calls default to that factor, including existing small-capacity workers.

The Stage 1 test passed without modification after recompilation: capacities
2.0 and 4.0 both executed reference service time 10.0 from timestamp 10.0 to
20.0. All 13 original standalone regressions also built and exited successfully.
This supports compatibility under the exercised cases, rather than proving
all possible workloads equivalent. Trace-enabled runs now include three extra
key/value fields on `[execute]` lines; the metrics/CSV schema is unchanged.

## 3. Deterministic results

Execution tests use `RandomScheduler(123)`, function/tenant/user ID 1, function
resources `{0.5 cores, 128 MB, 10 MB}`, worker memory/storage `4096 MB / 200 MB`,
reference service time 10.0, arrival 7.0, cold/warm delay 3.0/1.0, idle timeout
0.0, and no prewarmed containers. A/B/C each have one worker. D has two workers
with capacities 2.0 and 4.0, both at factor 1.0; invocation 2 arrives at 47.0.
The seeded real scheduler selects both workers, and the test asserts coverage
of both worker IDs. No scheduler stub or algorithm change is used.

All timestamps below are simulator time units, read from actual execute and
complete trace events. Duration is completion minus execution start, not arrival
latency. Absolute floating-point tolerance is 1e-9.

| Case | Invocation | Worker | CPU capacity | Reference | Factor | Start | Completion | Expected duration | Observed duration | Result |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A: baseline | 1 | 0 | 2.0 | 10.0 | 1.0 | 10.0 | 20.0 | 10.0 | 10.0 | PASS |
| B: lower factor | 1 | 0 | 2.0 | 10.0 | 0.5 | 10.0 | 30.0 | 20.0 | 20.0 | PASS |
| C: higher factor | 1 | 0 | 2.0 | 10.0 | 2.0 | 10.0 | 15.0 | 5.0 | 5.0 | PASS |
| D: CPU independence | 1 | 0 | 2.0 | 10.0 | 1.0 | 10.0 | 20.0 | 10.0 | 10.0 | PASS |
| D: CPU independence | 2 | 1 | 4.0 | 10.0 | 1.0 | 50.0 | 60.0 | 10.0 | 10.0 | PASS |

Each execution case checks unique execute/completion events, selected worker,
reference service time 10.0 from the engine's stored invocation at execution,
derived and observed durations, zero failures/drops, arrival counts, no queueing,
and zero CPU/memory/storage usage and active invocations after completion.
Retained containers are idle and their `last_used` matches completion.

Additional automated checks passed:

- Missing keys and the existing heterogeneity config retain both factors at 1.0.
- Parsed config -> actual ExperimentRunner -> engine trace: with CPU/memory
  scaling fixed at 1.0, normal factor 2.0 yields duration 5.0, alternate factor
  0.5 yields duration 20.0, and an enabled heterogeneity model with zero alternate
  workers uses normal factor 2.0 and duration 5.0.
- Factors 0, -1, positive infinity, and NaN are rejected by worker insertion,
  both config keys, and the execute-time guard after direct worker mutation.
  Invalid insertion leaves the platform unchanged. Programmatic configs with
  either factor set to zero are rejected by ExperimentRunner.

## 4. Build and regression commands

Executed from the repository root on macOS arm64, Apple clang 21.0.0 (also
invoked by the installed `g++`):

```sh
make
mkdir -p /tmp/kumo-stage2
g++ -std=c++17 -O2 -I./src -o /tmp/test_processing_factor tests/test_processing_factor.cpp
/tmp/test_processing_factor /tmp/kumo-stage2/processing
```

The Stage 2 test exited 0 with `[PROCESSING FACTOR TEST PASS]`. The optional
argument is a trace path prefix; its parent must exist. Existing trace files
with the same names are overwritten. Seven Stage 2 trace files are retained.

There is no Makefile test target. The exact loop below rebuilt and ran the
unchanged Stage 1 test plus all 13 original standalone tests; all 14 exited 0.
The extra argument supplies Stage 1's trace prefix and is ignored by the original
tests. Build/run logs and Stage 1 traces are retained in `/tmp/kumo-stage2`.

```sh
failed=0
for source in tests/test_*.cpp; do
  case "$source" in *test_processing_factor.cpp) continue ;; esac
  name=${source##*/}
  name=${name%.cpp}
  if g++ -std=c++17 -O2 -I./src -o "/tmp/kumo-stage2/$name" "$source" > "/tmp/kumo-stage2/$name.build.log" 2>&1; then
    if "/tmp/kumo-stage2/$name" "/tmp/kumo-stage2/$name" > "/tmp/kumo-stage2/$name.run.log" 2>&1; then
      echo "PASS $name"
    else
      echo "FAIL $name (execution)"
      cat "/tmp/kumo-stage2/$name.run.log"
      failed=1
    fi
  else
    echo "FAIL $name (build)"
    cat "/tmp/kumo-stage2/$name.build.log"
    failed=1
  fi
done
exit "$failed"
```

Some original regressions are print-only sanity tests. Existing nested-comment
warnings in `scheduler/registry.hpp:25` remain, including in the production
build and the new Stage 2 build. No test failures occurred. The separate engine
lifetime issue recorded in the Stage 1 report is unchanged; these normal-build
runs do not establish memory safety. The paper's artifact suite was not run.

## 5. Research interpretation and diff scope

Verified from source: the selected worker's independent processing factor now
transforms a local effective duration at actual execution; no invocation setter
or scheduler logic is changed. Capacity still controls feasibility separately.

Verified experimentally: the tested factors yield the specified normalized
durations; factor 1.0 preserves Stage 1 behavior, including independence from
the tested CPU-capacity difference. Config-to-worker wiring and invalid-factor
rejection are exercised automatically.

This is an experimental normalization abstraction. It is not a CPU frequency,
core count, calibrated processor speed, or claim to reproduce real hardware.
No cost model was added. Whether processing heterogeneity materially affects
scheduler evaluation, changes scheduler rankings, or improves fidelity relative
to hardware remains unestablished and requires later experiments.

Stage 2 changes five tracked files (four production headers and config comments)
and adds this report and one test. Stage 1's two pre-existing untracked additions
remain unchanged. No changes were committed or pushed.
