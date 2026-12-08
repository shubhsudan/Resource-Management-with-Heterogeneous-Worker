#!/usr/bin/env python3
"""Run the fixed 320-run matrix; retain failures and verify paired inputs."""
import argparse
import concurrent.futures
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil
import statistics
import subprocess
import sys

from aggregate_processing_heterogeneity import aggregate

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "configs/research/processing_heterogeneity.cfg"
BUILD = ROOT / "experiments/.build"
REVISION = "d506d2189bf2e726ef86d273705253bc9bf2c013"
SCHEDULERS = ("random", "spread", "helper", "openwhisk")
SEEDS = tuple(range(1, 21))
LEVELS = {"H0": 1.0, "H1": 0.9, "H2": 0.75, "H3": 0.5}
FIELDS = ("run_id", "status", "error", "scheduler", "seed", "heterogeneity_level",
          "normal_processing_factor", "alternate_processing_factor", "fraction_alternate_workers",
          "num_workers", "worker_cpu_cores", "worker_memory_mb", "worker_storage_mb",
          "total_arrivals", "completed_invocations", "dropped_invocations", "failed_invocations",
          "mean_latency", "p95_latency", "throughput", "observation_window", "max_queue_length",
          "service_time_model", "service_time_parameter", "workload_type", "arrival_rate",
          "num_tenants", "functions_per_tenant", "batch_size", "time_step", "cold_start_time",
          "warm_start_time", "idle_timeout", "queue_capacity", "alternate_executions",
          "normal_executions", "workload_sha256", "trace_sha256", "input_pairing_verified")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def command(args, log, cwd=ROOT):
    with Path(log).open("w") as stream:
        subprocess.run([str(arg) for arg in args], cwd=cwd, stdout=stream,
                       stderr=subprocess.STDOUT, check=True)


def config_values(text):
    return dict(line.split("=", 1) for line in text.splitlines()
                if line and not line.startswith("#") and "=" in line)


def write_config(path, scheduler, seed, factor):
    changes = {"scheduler": scheduler, "seed": str(seed),
               "hetero.small_processing_factor": str(factor)}
    lines = BASE.read_text().splitlines()
    for index, line in enumerate(lines):
        key = line.split("=", 1)[0]
        if key in changes:
            lines[index] = key + "=" + changes[key]
    path.write_text("\n".join(lines) + "\n")


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def events(path):
    with path.open() as stream:
        for line in stream:
            tokens = line.split()
            if not tokens or not tokens[0].startswith("["):
                continue
            yield tokens[0], dict(token.split("=", 1) for token in tokens[1:] if "=" in token)


def normalized_events(path):
    extras = {"reference_service_time", "processing_factor", "effective_service_time"}
    return [(event, sorted((key, value) for key, value in values.items() if key not in extras))
            for event, values in events(path)]


def read_metrics(directory, factor):
    inputs_path = directory / "inputs.csv"
    with inputs_path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    inputs = {int(row["invocation_id"]): row for row in rows}
    check(len(inputs) == len(rows) == 20000, "unexpected or duplicated workload IDs")
    with (directory / "workers.csv").open(newline="") as stream:
        workers = list(csv.DictReader(stream))
    check(len(workers) == 512, "unexpected worker count")
    for index, worker in enumerate(workers):
        check(int(worker["worker_id"]) == index and float(worker["cpu_capacity"]) == 1 and
              int(worker["memory_mb"]) == 4096 and int(worker["storage_mb"]) == 200,
              "capacity differs from homogeneous baseline")
        check(float(worker["processing_factor"]) == (factor if index < 256 else 1.0),
              "wrong processing class assignment")
    placed, executed, completed = set(), {}, set()
    latencies, last_completion, alternate = [], None, 0
    max_queue = 0
    placed_counts = [0] * 512
    for event, values in events(directory / "events.trace"):
        if event in ("[queue]", "[dequeue]"):
            max_queue = max(max_queue, int(values["qlen"]))
        if event not in ("[place]", "[execute]", "[complete]"):
            continue
        invocation = int(values["inv"])
        check(invocation in inputs, "trace invocation absent from actual recorded workload")
        reference = inputs[invocation]
        worker = int(values["worker"])
        timestamp = float(values["t"])
        check(0 <= worker < 512 and int(values["func"]) == int(reference["function_id"]),
              "trace worker/function mismatch")
        if event == "[place]":
            check(invocation not in placed and timestamp == float(reference["arrival_time"]) and
                  int(values["tenant"]) == int(reference["tenant_id"]), "placement/input mismatch")
            placed.add(invocation)
            placed_counts[worker] += 1
        elif event == "[execute]":
            check(invocation in placed and invocation not in executed, "duplicate or unplaced execution")
            expected_factor = factor if worker < 256 else 1.0
            check(float(values["reference_service_time"]) == float(reference["reference_service_time"]) and
                  float(values["processing_factor"]) == expected_factor, "reference/factor mismatch")
            check(float(values["effective_service_time"]) ==
                  float(reference["reference_service_time"]) / expected_factor, "effective duration mismatch")
            executed[invocation] = (timestamp, worker)
            alternate += worker < 256
        else:
            check(invocation in executed and invocation not in completed, "unexpected completion")
            start, selected = executed[invocation]
            check(worker == selected, "completion changed worker")
            check(math.isclose(timestamp - start, float(reference["reference_service_time"]) /
                               (factor if worker < 256 else 1.0), rel_tol=1e-9, abs_tol=1e-8),
                  "observed execution interval mismatch")
            completed.add(invocation)
            latencies.append(timestamp - float(reference["arrival_time"]))
            last_completion = timestamp if last_completion is None else max(last_completion, timestamp)
    with (directory / "engine.csv").open(newline="") as stream:
        engine = next(csv.DictReader(stream))
    total, drops = int(engine["total_arrivals"]), int(engine["dropped_invocations"])
    check(len(placed) == total == len(inputs) and len(completed) + drops == total,
          "invocation conservation failed")
    check(int(engine["failed_invocations"]) == drops, "unexplained invocation failures")
    check(max_queue == int(engine["max_queue_length"]), "trace/engine maximum queue mismatch")
    check(all(int(worker["placed_invocations"]) == placed_counts[index]
              for index, worker in enumerate(workers)), "worker placement metric mismatch")
    check(latencies and min(latencies) >= 0, "no completed invocations or negative latency")
    latencies.sort()
    window = last_completion - min(float(row["arrival_time"]) for row in rows)
    return {"total_arrivals": total, "completed_invocations": len(completed),
            "dropped_invocations": drops, "failed_invocations": int(engine["failed_invocations"]),
            "mean_latency": statistics.mean(latencies),
            "p95_latency": latencies[math.floor(.95 * (len(latencies) - 1))],
            "throughput": len(completed) / window, "observation_window": window,
            "max_queue_length": max_queue, "alternate_executions": alternate,
            "normal_executions": len(executed) - alternate, "workload_sha256": sha(inputs_path),
            "trace_sha256": sha(directory / "events.trace")}


def run_one(output, scheduler, seed, level):
    factor = LEVELS[level]
    run_id = f"{scheduler}_seed{seed:02d}_{level}_factor{factor:g}"
    directory = output / "runs" / run_id
    directory.mkdir(parents=True)
    config = directory / "config.cfg"
    write_config(config, scheduler, seed, factor)
    row = dict.fromkeys(FIELDS, "")
    row.update(run_id=run_id, status="failed", scheduler=scheduler, seed=seed,
               heterogeneity_level=level, normal_processing_factor=1.0,
               alternate_processing_factor=factor, fraction_alternate_workers=.5,
               num_workers=512, worker_cpu_cores=1.0, worker_memory_mb=4096, worker_storage_mb=200,
               service_time_model="exponential", service_time_parameter=100.0, workload_type="poisson",
               arrival_rate=.35, num_tenants=200, functions_per_tenant=20, batch_size=5000,
               time_step=5.0, cold_start_time=10.0, warm_start_time=1.0, idle_timeout=60.0,
               queue_capacity=20, input_pairing_verified=False)
    try:
        command([BUILD / "driver", config, directory], directory / "run.log")
        row.update(read_metrics(directory, factor))
        row["status"] = "ok"
    except Exception as error:
        row["error"] = f"{type(error).__name__}: {error}"
    return row, directory


def compress(path):
    # Fixed gzip timestamp keeps observer artifacts reproducible too.
    with path.open("rb") as source, path.with_suffix(path.suffix + ".gz").open("wb") as target:
        with gzip.GzipFile(filename="", fileobj=target, mode="wb", mtime=0) as zipped:
            shutil.copyfileobj(source, zipped)
    path.unlink()


def prerequisites(output):
    BUILD.mkdir(parents=True, exist_ok=True)
    logs = output / "validation"
    logs.mkdir()
    # Force rebuild: the original Makefile does not track header dependencies.
    command(["make", "-B"], logs / "production_build.log")
    for source in sorted((ROOT / "tests").glob("test_*.cpp")):
        binary = BUILD / source.stem
        command(["g++", "-std=c++17", "-O2", "-I./src", "-o", binary, source],
                logs / f"{source.stem}.build.log")
        command([binary, logs / source.stem], logs / f"{source.stem}.run.log")
    driver = ROOT / "experiments/processing_heterogeneity_driver.cpp"
    command(["g++", "-std=c++17", "-O2", "-I./src", "-o", BUILD / "driver", driver],
            logs / "driver_build.log")
    command([BUILD / "driver", "--check-registry"], logs / "registry.log")
    # Compile a precision-preserving wrapper around the actual original runner.
    # Bundled source preserves the reference without inheriting upstream commits.
    original = ROOT / "upstream" / REVISION
    baseline = json.loads((ROOT / "upstream/BASELINE.json").read_text())
    check(baseline["revision"] == REVISION, "unexpected upstream reference revision")
    for name, digest in baseline["files"].items():
        check(sha(original / name) == digest, f"upstream reference changed: {name}")
    command(["g++", "-std=c++17", "-O2", f"-I{original / 'src'}",
             "-DKUMO_STAGE3_REFERENCE", "-o", BUILD / "reference", driver],
            logs / "reference_build.log")


def write_record(output, rows, summaries, smoke):
    successes = sum(row["status"] == "ok" for row in rows)
    text = ["# Stage 3 processing-heterogeneity experiment record", "",
            f"Base revision: `{REVISION}` plus the recorded Stage 1/2 working-tree changes.", "",
            "## Design and seed methodology", "",
            "4 existing schedulers × 4 processing levels × seeds 1..20 = 320 planned runs. "
            "Seeds 1..20 match the released case-study sweep; all comparisons use the same seed. "
            "No seeds are replaced. Levels H0/H1/H2/H3 use alternate factors 1.0/0.90/0.75/0.50. "
            "Workers 0..255 are alternate; 256..511 retain factor 1.0. CPU/memory/storage remain "
            "homogeneous at 1 core / 4096 MB / 200 MB.", "",
            "The selected workload is Case Study B1's published zero-attack-intensity condition: "
            "Poisson arrivals at 0.35, 20,000 base invocations, 200 tenants × 20 functions, "
            "batches of 5,000, time step 5, exponential service mean 100 (fixed 20 inactive), "
            "queue capacity 20, idle timeout 60, and no prewarming. Cold/warm delays 10/1 and "
            "function resources 0.2 cores / 64 MB / 5 MB come from ExperimentRunner, not its config. "
            "The attack wrapper remains enabled at intensity zero and generates no attacks.", "",
            "## Smoke gate and full status", "",
            f"Expected: 320; recorded: {len(rows)}; successful: {successes}; failed: {len(rows)-successes}.", "",
            "| Smoke | Mean latency | p95 latency | Completed | Dropped | Alternate executions | Normal executions |",
            "| --- | --- | --- | --- | --- | --- | --- |"]
    for row in smoke:
        text.append("| " + " | ".join(str(row.get(key, "")) for key in
                    ("heterogeneity_level", "mean_latency", "p95_latency", "completed_invocations",
                     "dropped_invocations", "alternate_executions", "normal_executions")) + " |")
    text += ["", "The random/seed-1 H0 run was compared with the actual original d506d21 "
             "ExperimentRunner, compiled separately. All normalized trace events, including "
             "placements, starts, executions, completions, queueing, and cooling, match exactly. "
             "Only Stage 2's three extra execute fields are excluded from that comparison. "
             "Both worker classes must execute invocations in H0 and H3 before proceeding.", "",
             "## Descriptive aggregate results", "",
             "Values below are means across seeds, in simulator time units. Full sample standard "
             "deviations, medians and 95% confidence intervals are in aggregated.csv.", "",
             "| Scheduler | Level | n | Mean latency | p95 latency | Completed | Dropped | Max queue | Throughput |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for summary in summaries:
        values = [summary["scheduler"], summary["heterogeneity_level"], summary["successful_runs"]]
        values += [f"{summary[key + '_mean']:.6g}" if summary[key + '_mean'] != "" else ""
                   for key in ("mean_latency", "p95_latency", "completed_invocations",
                               "dropped_invocations", "max_queue_length", "throughput")]
        text.append("| " + " | ".join(map(str, values)) + " |")
    text += ["", "## Pairing, measurement and statistical method", "",
             "RecordingWorkload writes the actual invocation objects returned by the unchanged "
             "generator immediately before they are enqueued: IDs, function/tenant/user, arrival, "
             "reference service time, batch time and label. SHA-256 of this full-precision canonical "
             "CSV must match for every level and scheduler at a given seed; per-run configs must "
             "differ only in scheduler, seed and alternate factor. Traces independently verify "
             "each placement against these inputs and every executed reference service time. "
             "This verifies actual inputs, not merely equal RNG seeds.", "",
             "Mean and p95 latencies cover completed invocations only; drops and completions are "
             "reported separately and conservation is checked. p95 uses Kumo's floor(0.95*(n-1)) "
             "order statistic across all completions (not an average of tenant percentiles). "
             "Throughput = completed / (last completion - first arrival), excluding idle-cooling "
             "tail events. Max queue length is the engine's existing max_q_seen_ metric, checked "
             "against traces; mean queue occupancy is not exposed and is not invented. "
             "workers.csv retains all 512 per-worker placement counts per run. Logger precision "
             "is set to 17 digits only by the research driver.", "",
             "Each reported CI is a two-sided Student-t interval for the across-seed mean: "
             "mean ± 2.093024054408263 × sample SD / sqrt(20), df=19. These assume independent "
             "seed replicates and approximate suitability of a t interval. The aggregate CSV "
             "also reports within-seed Hk−H0 differences with the same descriptive summaries. "
             "Incomplete groups retain their actual n and receive no CI. Zero-count CIs may "
             "degenerate to zero; this does not establish a population drop rate of zero. "
             "No significance tests, multiplicity correction, or scheduler ranking claim is made.", "",
             "## Reproduction, source scope and limitations", "",
             "Run `bash experiments/run_processing_heterogeneity_sweep.sh` from the repository "
             "root. It force-builds production Kumo, executes all 15 standalone tests, builds "
             "the observer and original reference, gates on smoke checks, runs the complete "
             "matrix, and aggregates it. Python uses only the standard library; C++17 follows "
             "the repository conventions. An existing output directory is refused; use "
             "`--output /path/to/new-directory` for a fresh repetition. `--jobs` controls only "
             "independent run processes, not seeds or the matrix.", "",
             "Reaggregate with `python3 experiments/aggregate_processing_heterogeneity.py "
             "experiments/results/processing_heterogeneity/raw.csv "
             "experiments/results/processing_heterogeneity/aggregated.csv`. Raw rows are written "
             "once per attempted run; errors/logs are retained. Completed smoke runs are included "
             "once in the 320-run matrix. Gzipped inputs and traces are retained per run. "
             "metadata.json and source_manifest.json record revision, commands, compiler, source "
             "hashes and design; validation/ retains build/test logs.", "",
             "No production files are changed by Stage 3. The standalone driver's platform setup "
             "mirrors the selected production-runner path and rejects unsupported designs; the "
             "original-runner trace gate checks that mirror for the smoke configuration. A future "
             "production setup change requires rechecking this driver. The existing B1 attacker "
             "function ID 20 overlaps a normal function; its profile replacement is preserved "
             "even though attack intensity is zero. The pre-existing engine lifetime issue "
             "documented in Stage 1 and registry nested-comment warning are not repaired. "
             "Normal-build regressions do not establish memory safety. Standard-library RNG "
             "distribution/hash implementations may differ across toolchains, so cross-platform "
             "bitwise reproducibility is not assumed.", "",
             "## Research interpretation", "",
             "**Observed:** The tables and paired-delta columns describe measured changes under "
             "the fixed synthetic workload and factor levels, preserving every seed and outcome. "
             "Read actual completion/drop counts alongside latency; no scheduler is declared a winner.", "",
             "**Interpretation:** Differences quantify sensitivity to the normalized processing "
             "abstraction in this condition. Longer service can also change placement, warm/cold "
             "starts and queueing; this is expected downstream behavior with unchanged algorithms. "
             "A numerical effect is not by itself a domain-specific threshold of materiality.", "",
             "**Not yet established:** Real-hardware fidelity or improved accuracy; calibration "
             "of any factor to real CPUs; statistical significance; stable scheduler rankings; "
             "generalization to other load intensities, worker counts, or workload distributions.", ""]
    (output / "EXPERIMENT.md").write_text("\n".join(text))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "experiments/results/processing_heterogeneity")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    check(args.jobs > 0, "jobs must be positive")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    values = config_values(BASE.read_text())
    base_keys = {key: value for key, value in values.items()
                 if key not in ("scheduler", "seed", "hetero.small_processing_factor")}
    rows, canonical = [], {}
    smoke = []
    with (output / "raw.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()

        def accept(result):
            row, directory = result
            if row["status"] == "ok":
                try:
                    current = config_values((directory / "config.cfg").read_text())
                    check({key: value for key, value in current.items()
                           if key not in ("scheduler", "seed", "hetero.small_processing_factor")} == base_keys,
                          "unintended configuration difference")
                    seed = row["seed"]
                    canonical.setdefault(seed, row["workload_sha256"])
                    check(canonical[seed] == row["workload_sha256"], "paired actual workload inputs differ")
                    row["input_pairing_verified"] = True
                except Exception as error:
                    row.update(status="failed", error=str(error))
            rows.append(row)
            writer.writerow(row)
            stream.flush()
            for name in ("inputs.csv", "events.trace"):
                if (directory / name).exists():
                    compress(directory / name)
            return row

        print("Building production, Stage 1/2 tests and all original regressions...", flush=True)
        prerequisites(output)
        manifest_files = sorted([*ROOT.glob("src/**/*.hpp"), *ROOT.glob("src/*.cpp"),
                                 *ROOT.glob("tests/test_*.cpp"), *ROOT.glob("experiments/*.py"),
                                 *ROOT.glob("experiments/*.cpp"), *ROOT.glob("experiments/*.sh"), BASE])
        (output / "source_manifest.json").write_text(json.dumps(
            {str(path.relative_to(ROOT)): sha(path) for path in manifest_files}, indent=2) + "\n")
        metadata = {"base_revision": REVISION, "head": subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                    "schedulers": SCHEDULERS, "seeds": SEEDS, "levels": LEVELS,
                    "command": ["bash", "experiments/run_processing_heterogeneity_sweep.sh", *sys.argv[1:]],
                    "compiler": subprocess.check_output(["g++", "--version"], text=True),
                    "python": sys.version, "jobs": args.jobs}
        (output / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
        (output / "production_changes.patch").write_bytes(subprocess.check_output(["git", "diff", "--", "src"], cwd=ROOT))

        print("Smoke: random / seed 1 / H0 and H3", flush=True)
        h0_result = run_one(output, "random", 1, "H0")
        h0, h0_directory = h0_result
        reference = output / "original_reference"
        reference.mkdir()
        matches = False
        try:
            command([BUILD / "reference", h0_directory / "config.cfg", reference], reference / "run.log")
            matches = normalized_events(h0_directory / "events.trace") == normalized_events(reference / "events.trace")
        except Exception as error:
            h0.update(status="failed", error=f"original-reference check failed: {error}")
        (output / "smoke_reference.json").write_text(json.dumps({"original_revision": REVISION,
            "normalized_events_exactly_equal": matches}, indent=2) + "\n")
        if not matches:
            h0.update(status="failed", error="H0 differs from original production runner trace")
        smoke.append(accept(h0_result))
        smoke.append(accept(run_one(output, "random", 1, "H3")))
        smoke_ok = all(row["status"] == "ok" and row["alternate_executions"] > 0 and
                       row["normal_executions"] > 0 for row in smoke)
        if not smoke_ok:
            summaries = aggregate(output / "raw.csv", output / "aggregated.csv")
            write_record(output, rows, summaries, smoke)
            raise RuntimeError("smoke gate failed; evidence retained; full sweep not started")
        compress(reference / "events.trace")
        print("Smoke passed; H0 matches original; both classes exercised. Running full matrix...", flush=True)
        tasks = [(scheduler, seed, level) for scheduler in SCHEDULERS for seed in SEEDS for level in LEVELS
                 if (scheduler, seed, level) not in (("random", 1, "H0"), ("random", 1, "H3"))]
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            # Consume in matrix order for stable raw row ordering; processes remain independent.
            for result in pool.map(lambda task: run_one(output, *task), tasks):
                row = accept(result)
                if len(rows) % 20 == 0 or row["status"] != "ok":
                    print(f"{len(rows)}/320 recorded; {sum(r['status'] != 'ok' for r in rows)} failed", flush=True)
    check(len(rows) == 320, "incomplete matrix")
    summaries = aggregate(output / "raw.csv", output / "aggregated.csv")
    write_record(output, rows, summaries, smoke)
    failures = sum(row["status"] != "ok" for row in rows)
    print(f"Finished: {320-failures}/320 successful, {failures} failed. Results: {output}", flush=True)
    return int(failures > 0)


if __name__ == "__main__":
    sys.exit(main())
