"""E2 observer/measurement helpers; no production simulator changes."""
import csv
import gzip
import json
import math
from pathlib import Path
import shutil
import statistics
import subprocess
import time

from run_processing_heterogeneity_sweep import (
    ROOT, BUILD, SCHEDULERS, SEEDS, check, command, config_values, sha, events,
    prerequisites,
)

BASE = ROOT / "configs/research/constant_capability_heterogeneity.cfg"
DRIVER = BUILD / "constant_capability_driver"
LEVELS = {"H0": (1., 1.), "H1": (.9, 1.1), "H2": (.75, 1.25), "H3": (.5, 1.5)}
RATES = (.035, .35, 3.5, 7., 14., 21., 28., 42.)
METRICS = ("mean_latency", "p95_latency", "completed_invocations", "dropped_invocations",
           "max_queue_length", "throughput", "observation_window", "engine_final_time",
           "runtime_seconds", "mean_total_queue_length", "execution_occupancy_class_A",
           "execution_occupancy_class_B", "executions_class_A", "executions_class_B")
FIELDS = ("experiment_type", "run_id", "status", "error", "scheduler", "seed", "load_level",
          "arrival_rate", "heterogeneity_level", "factor_class_A", "factor_class_B",
          "mean_processing_factor", "fraction_class_A", "fraction_class_B", "num_workers",
          "worker_cpu_cores", "worker_memory_mb", "worker_storage_mb", "total_arrivals",
          "failed_invocations", *METRICS, "workload_input_hash", "trace_hash",
          "input_pairing_verified", "service_time_model", "service_time_mean", "num_tenants",
          "functions_per_tenant", "batch_size", "time_step", "cold_start_time", "warm_start_time",
          "idle_timeout", "queue_capacity", "placements_class_A", "placements_class_B")


def write_csv(path, rows, fields=None):
    with Path(path).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    with Path(path).open(newline="") as stream:
        return list(csv.DictReader(stream))


def snapshot(output):
    source_dir = output / "sources"
    source_dir.mkdir()
    files = [BASE, ROOT / "experiments/constant_capability_driver.cpp",
             *ROOT.glob("experiments/*constant_capability*.py"),
             ROOT / "experiments/run_constant_capability_heterogeneity.sh",
             ROOT / "experiments/run_processing_heterogeneity_sweep.py",
             ROOT / "experiments/aggregate_processing_heterogeneity.py"]
    hashes = {}
    for path in files:
        if path.exists():
            target = source_dir / path.name
            shutil.copyfile(path, target)
            hashes[str(path.relative_to(ROOT))] = sha(path)
    for path in sorted(ROOT.glob("src/**/*.hpp")):
        hashes[str(path.relative_to(ROOT))] = sha(path)
    (output / "source_manifest.json").write_text(json.dumps(hashes, indent=2) + "\n")
    (output / "production_changes.patch").write_bytes(
        subprocess.check_output(["git", "diff", "--", "src"], cwd=ROOT))


def validate(output):
    prerequisites(output)
    command(["g++", "-std=c++17", "-O2", "-I./src", "-o", DRIVER,
             ROOT / "experiments/constant_capability_driver.cpp"], output / "validation/stage4_driver_build.log")


def config(path, scheduler, seed, rate, level):
    a, b = LEVELS[level]
    check(math.isclose((a + b) / 2, 1., abs_tol=1e-12), "nominal rate mean is not 1.0")
    values = config_values(BASE.read_text())
    values.update(scheduler=scheduler, seed=str(seed), arrival_rate=str(rate))
    values["hetero.small_processing_factor"] = str(a)
    values["worker.processing_factor"] = str(b)
    path.write_text("\n".join(f"{key}={value}" for key, value in values.items()) + "\n")


def measure(directory, a, b):
    inputs = read_csv(directory / "inputs.csv")
    invocations = {int(row["invocation_id"]): row for row in inputs}
    check(len(invocations) == len(inputs) == 20000, "missing/duplicate submitted inputs")
    workers = read_csv(directory / "workers.csv")
    check(len(workers) == 512, "worker count changed")
    for index, worker in enumerate(workers):
        check(int(worker["worker_id"]) == index and float(worker["cpu_capacity"]) == 1. and
              int(worker["memory_mb"]) == 4096 and int(worker["storage_mb"]) == 200,
              "worker resource capacity changed")
        check(float(worker["processing_factor"]) == (a if index < 256 else b), "class factor mismatch")
    check(math.isclose(statistics.mean(float(w["processing_factor"]) for w in workers), 1., abs_tol=1e-12),
          "actual configured worker-rate mean differs from 1.0")
    placed, executed, completed = set(), {}, set()
    placements = [0] * 512
    execution_counts, execution_area = [0, 0], [0., 0.]
    queue_state, queue_area = {}, 0.
    max_queue, latencies, last_completion = 0, [], None
    for event, values in events(directory / "events.trace"):
        if event in ("[queue]", "[dequeue]"):
            worker, timestamp, length = int(values["worker"]), float(values["t"]), int(values["qlen"])
            previous_time, previous_length = queue_state.get(worker, (timestamp, 0))
            check(timestamp >= previous_time, "queue time reversal")
            queue_area += previous_length * (timestamp - previous_time)
            queue_state[worker] = timestamp, length
            max_queue = max(max_queue, length)
        if event not in ("[place]", "[execute]", "[complete]"):
            continue
        identifier, worker, timestamp = int(values["inv"]), int(values["worker"]), float(values["t"])
        check(identifier in invocations and 0 <= worker < 512, "unknown invocation/worker")
        inv = invocations[identifier]
        reference, factor = float(inv["reference_service_time"]), a if worker < 256 else b
        check(int(values["func"]) == int(inv["function_id"]), "function mismatch")
        if event == "[place]":
            check(identifier not in placed and timestamp == float(inv["arrival_time"]) and
                  int(values["tenant"]) == int(inv["tenant_id"]), "placement/input mismatch")
            placed.add(identifier)
            placements[worker] += 1
        elif event == "[execute]":
            check(identifier in placed and identifier not in executed, "duplicate/unplaced execution")
            check(float(values["reference_service_time"]) == reference and
                  float(values["processing_factor"]) == factor and
                  float(values["effective_service_time"]) == reference / factor, "execution model mismatch")
            executed[identifier] = timestamp, worker
            execution_counts[worker >= 256] += 1
        else:
            check(identifier in executed and identifier not in completed, "unexpected completion")
            start, selected = executed[identifier]
            check(selected == worker and math.isclose(timestamp-start, reference/factor,
                  rel_tol=1e-9, abs_tol=1e-8), "observed duration mismatch")
            completed.add(identifier)
            execution_area[worker >= 256] += timestamp - start
            latencies.append(timestamp - float(inv["arrival_time"]))
            last_completion = timestamp if last_completion is None else max(last_completion, timestamp)
    engine = read_csv(directory / "engine.csv")[0]
    total, drops = int(engine["total_arrivals"]), int(engine["dropped_invocations"])
    check(len(placed) == total == len(inputs) and len(completed) + drops == total,
          "invocation conservation failed")
    check(int(engine["failed_invocations"]) == drops, "unexplained failures")
    check(max_queue == int(engine["max_queue_length"]), "queue maximum mismatch")
    check(all(length == 0 for _, length in queue_state.values()), "queue not drained")
    check(all(int(w["placed_invocations"]) == placements[i] for i, w in enumerate(workers)),
          "worker placement counts mismatch")
    check(latencies and min(latencies) >= 0, "empty/negative completion latency")
    latencies.sort()
    horizon = last_completion - min(float(inv["arrival_time"]) for inv in inputs)
    return dict(total_arrivals=total, completed_invocations=len(completed), dropped_invocations=drops,
                failed_invocations=int(engine["failed_invocations"]), mean_latency=statistics.mean(latencies),
                p95_latency=latencies[math.floor(.95 * (len(latencies)-1))], max_queue_length=max_queue,
                throughput=len(completed)/horizon, observation_window=horizon,
                engine_final_time=float(engine["engine_final_time"]), mean_total_queue_length=queue_area/horizon,
                execution_occupancy_class_A=execution_area[0]/(256*horizon),
                execution_occupancy_class_B=execution_area[1]/(256*horizon),
                executions_class_A=execution_counts[0], executions_class_B=execution_counts[1],
                placements_class_A=sum(placements[:256]), placements_class_B=sum(placements[256:]),
                workload_input_hash=sha(directory / "inputs.csv"), trace_hash=sha(directory / "events.trace"))


def run_one(output, scheduler, seed, load, rate, level, experiment="E2", suffix=""):
    a, b = LEVELS[level]
    identifier = f"{scheduler}_seed{seed:02d}_{load}_{level}{suffix}"
    directory = output / "runs" / identifier
    directory.mkdir(parents=True)
    config(directory / "config.cfg", scheduler, seed, rate, level)
    row = dict.fromkeys(FIELDS, "")
    row.update(experiment_type=experiment, run_id=identifier, status="failed", scheduler=scheduler,
               seed=seed, load_level=load, arrival_rate=rate, heterogeneity_level=level,
               factor_class_A=a, factor_class_B=b, mean_processing_factor=(a+b)/2,
               fraction_class_A=.5, fraction_class_B=.5, num_workers=512, worker_cpu_cores=1.,
               worker_memory_mb=4096, worker_storage_mb=200, service_time_model="exponential",
               service_time_mean=100., num_tenants=200, functions_per_tenant=20, batch_size=5000,
               time_step=5., cold_start_time=10., warm_start_time=1., idle_timeout=60., queue_capacity=20,
               input_pairing_verified=False)
    try:
        start = time.monotonic()
        command([DRIVER, directory / "config.cfg", directory], directory / "run.log")
        row["runtime_seconds"] = time.monotonic() - start
        row.update(measure(directory, a, b))
        row["status"] = "ok"
    except Exception as error:
        row["error"] = f"{type(error).__name__}: {error}"
    return row, directory


def retain(result):
    row, directory = result
    for name in ("inputs.csv", "events.trace"):
        path = directory / name
        if path.exists():
            # Observer-only compression level; uncompressed content hashes are
            # invariant. Level 1 avoids making evidence compression dominate E2.
            with path.open("rb") as source, path.with_suffix(path.suffix + ".gz").open("wb") as target:
                with gzip.GzipFile(filename="", fileobj=target, mode="wb", mtime=0, compresslevel=1) as zipped:
                    shutil.copyfileobj(source, zipped)
            path.unlink()
    return row
