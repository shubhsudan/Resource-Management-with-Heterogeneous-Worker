# Stage 1: execution-duration baseline

## Revision and scope

Tested repository: https://github.com/shubhsudan/kumo

Base commit: `d506d2189bf2e726ef86d273705253bc9bf2c013`.
The requested `v1.0-ccgrid2026` tag/branch is absent from this repository.
The user confirmed this is the available copy; these findings apply to the
commit above, without asserting equivalence to the unavailable release.

The experiment demonstrates that, under the tested configuration, Kumo's
execution interval equals the invocation's configured service time and does
not vary with the tested worker CPU-capacity configuration.

## Verified from source code

Inspected `src/model/platform_state.hpp`, `src/model/app.hpp`,
`src/core/engine.hpp`, `src/core/experiment_runner.hpp`,
`src/metrics/metrics.hpp`, `src/config/experiment_config.hpp`,
`configs/hetero_example.cfg`, `src/common/types.hpp`,
`src/core/trace_logger.hpp`, the scheduler interface and `RandomScheduler`,
the Makefile, and engine/container tests.

- `ResourceConfig` represents CPU as `double` cores, memory and storage as
  `std::size_t` MB. `WorkerView` holds total capacity and current usage.
  `PlatformState::can_host()` compares remaining resources to function needs.
- `Invocation::service_time()` returns a stored `Duration` (`double`).
  `ExperimentRunner::run_single()` configures workload service times separately
  from worker capacities. Its heterogeneity setup scales worker CPU/memory
  capacity and leaves storage unchanged.
- The engine asks `Scheduler::schedule()` for placement. `RandomScheduler`
  filters workers by capacity, then selects a candidate using its seeded RNG.
- `Engine::handle_invocation_start()` schedules an execution event after the
  cold/warm delay. `handle_invocation_execute()` checks capacity, queues/drops
  if needed, and allocates resources when execution actually starts.
- That handler calculates completion as `current_time_ + inv.service_time()`.
  The selected worker participates in admission and allocation, but its
  capacity does not enter this duration calculation.
- Completion releases resources and marks the container idle.
- Metrics store execution-start timestamps privately and erase them on finish;
  public latency summaries measure finish minus arrival. Existing trace events
  expose the actual execution and completion timestamps, so no production
  instrumentation was added.

## Experiment and actual results

Each run creates exactly one worker and one invocation. Both use
`RandomScheduler(123)`, invocation/function/tenant/user ID `1`, worker ID `0`,
arrival `7.0`, fixed service time `10.0`, and function resources
`{0.5 cores, 128 MB memory, 10 MB storage}`. Worker memory/storage remain
`4096 MB / 200 MB`. Only worker CPU capacity changes. Cold/warm delays are
`3.0 / 1.0`; no prewarmed container is supplied. Idle timeout is `0.0` to retain
the completed container for inspection. Times are simulator time units.

| Run | Invocation | Function | Worker | CPU capacity | Service time | Execution start | Completion | Observed duration | Expected duration | Result |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 1 | 1 | 0 | 2.0 | 10.0 | 10.0 | 20.0 | 10.0 | 10.0 | PASS |
| B | 1 | 1 | 0 | 4.0 | 10.0 | 10.0 | 20.0 | 10.0 | 10.0 | PASS |

The test reads `[execute]` and `[complete]` events from the existing logger,
verifies their IDs and unique occurrence, and subtracts their timestamps.
The integer-valued timestamps avoid the logger's default precision limitation.
Absolute floating-point tolerance is `1e-9`.

Assertions passed for duration equal to service time in both runs, equality
between runs, one arrival/placement/cold start, no queue/dequeue events, zero
failures and drops, resource allocation while running, and full resource release
after completion. The retained container is idle with one lifetime invocation;
its `last_used` and the final engine time equal the traced completion timestamp.
The mean end-to-end latency is separately checked as `13.0`, demonstrating
that the measured execution interval excludes the cold-start delay.

## Reproduction and regression validation

Run from the repository root. Commands executed successfully on macOS arm64
using Apple clang 21.0.0 (the installed `g++` command also invokes clang):

```sh
make
mkdir -p /tmp/kumo-stage1
g++ -std=c++17 -O2 -I./src -o /tmp/kumo-stage1/test_execution_duration_baseline tests/test_execution_duration_baseline.cpp
/tmp/kumo-stage1/test_execution_duration_baseline /tmp/kumo-stage1/baseline
```

The baseline prints the results as CSV rows followed by a PASS/FAIL marker.
The optional argument is a trace filename prefix; its parent directory must
exist. The command above retains `baseline_cpu2.trace` and `baseline_cpu4.trace`
in `/tmp/kumo-stage1`. Existing files at those names are overwritten.

The Makefile has no automated test target. All 13 existing standalone tests
were compiled and executed manually using this exact loop; all built and
exited successfully. Some existing tests are print-only sanity checks, so a
zero exit does not imply comprehensive assertions.

```sh
failed=0
for source in tests/test_*.cpp; do
  case "$source" in *test_execution_duration_baseline.cpp) continue ;; esac
  name=${source##*/}
  name=${name%.cpp}
  if g++ -std=c++17 -O2 -I./src -o "/tmp/kumo-stage1/$name" "$source" > "/tmp/kumo-stage1/$name.build.log" 2>&1; then
    if "/tmp/kumo-stage1/$name" > "/tmp/kumo-stage1/$name.run.log" 2>&1; then
      echo "PASS $name"
    else
      echo "FAIL $name (execution)"
      cat "/tmp/kumo-stage1/$name.run.log"
      failed=1
    fi
  else
    echo "FAIL $name (build)"
    cat "/tmp/kumo-stage1/$name.build.log"
    failed=1
  fi
done
exit "$failed"
```

The production build and four regression builds emit an existing nested-comment
warning in `src/scheduler/registry.hpp:25`. No compiler errors occurred.
The published artifact reproduction suite was not run; this is a Stage 1
behavioral test rather than a reproduction of the paper's experiments.

## Patch scope and separate source observation

Only two files are added: `test_execution_duration_baseline.cpp` implements the
test and `execution_duration_baseline.md` records its evidence and commands.
Production code, schedulers, metrics, configs, workloads, resource requirements,
and service-time semantics are unchanged.

An unrelated lifetime issue was observed in `Engine`: several paths erase
`inv_map_`'s entry before subsequently reading `inv.id()` through the reference
to that erased entry (including completion at lines 426–427 in the base
revision). This was not fixed. It did not prevent the reported normal-build
runs from completing; these runs do not establish memory safety.

## Not yet established

- Whether worker processing heterogeneity matters materially to Kumo scheduler
  evaluation.
- Whether scheduler rankings change.
- Whether Kumo's model is inaccurate relative to real hardware.

These questions require later experimental stages. This test makes no claim
about real CPU speed, hardware performance, or scheduler-performance impact.
