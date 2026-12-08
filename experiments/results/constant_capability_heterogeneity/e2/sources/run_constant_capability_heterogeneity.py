#!/usr/bin/env python3
"""Stage 4A characterization followed by gated E2; preserve E1 results."""
import argparse
import concurrent.futures
import csv
import json
from pathlib import Path
import subprocess

from constant_capability_common import (
    ROOT, SEEDS, RATES, SCHEDULERS, LEVELS, FIELDS, METRICS, check, run_one, retain,
    read_csv, write_csv, snapshot, validate, sha,
)
from run_processing_heterogeneity_sweep import config_values
from aggregate_constant_capability import aggregate


def execute(output, tasks, jobs, experiment):
    rows = []
    pairing = {}
    configurations = {}
    with (output / "raw.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            for result in pool.map(lambda task: run_one(output, *task, experiment=experiment), tasks):
                row, directory = result
                if row["status"] == "ok":
                    current = config_values((directory / "config.cfg").read_text())
                    invariant = {key: value for key, value in current.items() if key not in
                                 ("hetero.small_processing_factor", "worker.processing_factor")}
                    configuration_key = row["scheduler"], row["load_level"], row["seed"]
                    configurations.setdefault(configuration_key, invariant)
                    if configurations[configuration_key] != invariant:
                        row.update(status="failed", error="non-factor configuration differs in a paired group")
                    key = row["load_level"], row["seed"]
                    pairing.setdefault(key, row["workload_input_hash"])
                    if pairing[key] != row["workload_input_hash"]:
                        row.update(status="failed", error="actual submitted paired workload inputs differ")
                    else:
                        row["input_pairing_verified"] = True
                rows.append(row)
                writer.writerow(row)
                stream.flush()
                retain(result)
                if len(rows) % 20 == 0 or row["status"] != "ok":
                    print(f"{experiment}: {len(rows)}/{len(tasks)} recorded; "
                          f"{sum(r['status'] != 'ok' for r in rows)} failures", flush=True)
    aggregate(output / "raw.csv", output)
    return rows


def characterize(root, jobs):
    output = root / "load_characterization"
    output.mkdir(parents=True, exist_ok=False)
    snapshot(output)
    validate(output)
    tasks = [("random", seed, f"rate_{rate:g}", rate, "H0") for rate in RATES for seed in SEEDS]
    rows = execute(output, tasks, jobs, "Stage4A")
    check(all(r["status"] == "ok" for r in rows), "load characterization has failed runs; E2 blocked")
    # Repeat every coarse point's first seed to verify determinism under pressure.
    repeats = []
    for rate in RATES:
        result = run_one(output, "random", 1, f"rate_{rate:g}", rate, "H0", "Stage4A", "_repeat")
        row = result[0]
        original = next(r for r in rows if r["seed"] == 1 and r["arrival_rate"] == rate)
        matches = row["status"] == "ok" and all(row[key] == original[key] for key in
                  ("workload_input_hash", "trace_hash", *[m for m in METRICS if m != "runtime_seconds"]))
        row["input_pairing_verified"] = matches
        repeats.append(row)
        retain(result)
    write_csv(output / "repeatability.csv", repeats, FIELDS)
    stable = all(r["input_pairing_verified"] for r in repeats)
    report = {"planned": 160, "successful": sum(r["status"] == "ok" for r in rows),
              "failed": sum(r["status"] != "ok" for r in rows), "repeatability_verified": stable}
    (output / "phase_status.json").write_text(json.dumps(report, indent=2) + "\n")
    print("STAGE 4A RESULTS (means across 20 seeds)", flush=True)
    for group in sorted(read_csv(output / "aggregated.csv"), key=lambda r: float(r["arrival_rate"])):
        print({key: group[key] for key in ("arrival_rate", "mean_latency_mean", "p95_latency_mean",
              "max_queue_length_mean", "dropped_invocations_mean", "throughput_mean")}, flush=True)
    check(stable, "load characterization is not reproducible; E2 blocked")
    return output


def selected_loads(root):
    load = root / "load_characterization"
    status = json.loads((load / "phase_status.json").read_text())
    check(status["successful"] == 160 and status["failed"] == 0 and status["repeatability_verified"],
          "Stage 4A stability gate failed")
    check(subprocess.check_output(["git", "diff", "--", "src"], cwd=ROOT) ==
          (load / "production_changes.patch").read_bytes(), "production changed since characterization")
    selection = json.loads((load / "operating_points.json").read_text())
    check(selection["gate_passed"] and len(selection["points"]) in (3, 4), "load-region gate failed")
    return selection["points"]


def choose_operating_points(root):
    """Rules fixed from the completed random-only coarse characterization."""
    directory = root / "load_characterization"
    status = json.loads((directory / "phase_status.json").read_text())
    check(status["successful"] == 160 and status["failed"] == 0 and status["repeatability_verified"],
          "unstable or incomplete characterization; full E2 is blocked")
    groups = sorted(read_csv(directory / "aggregated.csv"), key=lambda row: float(row["arrival_rate"]))
    low = next(row for row in groups if float(row["arrival_rate"]) == .35)
    loss = next((row for row in groups if float(row["dropped_invocations_mean"]) > 0), None)
    check(loss is not None, "no observed loss onset; extend characterization before E2")
    preceding = [row for row in groups if float(row["arrival_rate"]) < float(loss["arrival_rate"]) and
                 float(row["dropped_invocations_mean"]) == 0]
    check(len(preceding) >= 3, "insufficient distinct pre-loss regions")
    high, medium = preceding[-1], preceding[-2]
    e1 = json.loads((ROOT / "experiments/results/processing_heterogeneity/audit.json").read_text())
    check(float(high["max_queue_length_mean"]) > float(medium["max_queue_length_mean"]) >
          float(low["max_queue_length_mean"]), "queue evidence does not separate three regions")
    check(float(high["mean_latency_mean"]) > float(medium["mean_latency_mean"]) >
          float(low["mean_latency_mean"]), "latency evidence does not separate three regions")
    check(float(high["max_queue_length_mean"]) > e1["maximum_queue_length_observed"],
          "selected high load does not exceed E1 scheduling pressure")
    points = []
    for label, row in (("low", low), ("medium", medium), ("high", high), ("near_saturation", loss)):
        evidence = (f"mean latency {float(row['mean_latency_mean']):.6g}, mean p95 "
                    f"{float(row['p95_latency_mean']):.6g}, mean max queue "
                    f"{float(row['max_queue_length_mean']):.6g}, mean drops "
                    f"{float(row['dropped_invocations_mean']):.6g}, throughput "
                    f"{float(row['throughput_mean']):.6g}.")
        points.append(dict(load_level=label, arrival_rate=float(row["arrival_rate"]), evidence=evidence))
    check(len({p["arrival_rate"] for p in points}) == 4, "operating points are not distinct")
    selection = dict(gate_passed=True, points=points,
        rule="Original 0.35 control; first observed drop onset; last and penultimate drop-free coarse points before onset.",
        selection_basis="random only, all 20 seeds, before any E2 scheduler comparison",
        all_rates_repeated_seed1=True, high_exceeds_e1_max_queue=True,
        production_unchanged=True)
    (directory / "operating_points.json").write_text(json.dumps(selection, indent=2) + "\n")
    for point in points:
        print("SELECTED", point, flush=True)
    return points


def smoke(root, jobs):
    points = selected_loads(root)
    output = root / "smoke"
    output.mkdir(parents=True, exist_ok=False)
    snapshot(output)
    validate(output)  # Repeat regressions after all Stage 4 infrastructure exists.
    chosen = [point for point in points if point["load_level"] in ("medium", "high")]
    check(len(chosen) == 2, "need defensible medium/high operating points")
    tasks = [("random", 1, point["load_level"], point["arrival_rate"], level)
             for point in chosen for level in ("H0", "H3")]
    rows = execute(output, tasks, jobs, "E2_smoke")
    baseline = read_csv(root / "load_characterization/raw.csv")
    for row in rows:
        check(row["status"] == "ok" and row["executions_class_A"] > 0 and row["executions_class_B"] > 0,
              "E2 smoke failed or missed a worker class")
        if row["heterogeneity_level"] == "H0":
            original = next(r for r in baseline if int(r["seed"]) == 1 and
                            float(r["arrival_rate"]) == row["arrival_rate"])
            check(row["workload_input_hash"] == original["workload_input_hash"] and
                  row["trace_hash"] == original["trace_hash"], "H0 differs from homogeneous Stage 4A")
        print("SMOKE", {key: row[key] for key in ("load_level", "heterogeneity_level", "arrival_rate",
              "mean_latency", "p95_latency", "completed_invocations", "dropped_invocations",
              "max_queue_length", "executions_class_A", "executions_class_B")}, flush=True)
    (output / "gate.json").write_text(json.dumps({"passed": True,
        "h0_matches_stage4a_trace_exactly": True, "both_classes_exercised": True,
        "paired_inputs_equal": True, "nominal_mean": 1.0}, indent=2) + "\n")
    return rows


def matrix(root, jobs):
    points = selected_loads(root)
    check(json.loads((root / "smoke/gate.json").read_text())["passed"], "smoke gate failed")
    check(subprocess.check_output(["git", "diff", "--", "src"], cwd=ROOT) ==
          (root / "smoke/production_changes.patch").read_bytes(), "production changed after smoke")
    output = root / "e2"
    output.mkdir(parents=True, exist_ok=False)
    snapshot(output)
    tasks = [(scheduler, seed, point["load_level"], point["arrival_rate"], level)
             for scheduler in SCHEDULERS for point in points for seed in SEEDS for level in LEVELS]
    rows = execute(output, tasks, jobs, "E2")
    expected = 4 * 4 * len(points) * 20
    check(len(rows) == expected, "incomplete E2 matrix")
    status = {"expected_runs": expected, "successful_runs": sum(r["status"] == "ok" for r in rows),
              "failed_runs": sum(r["status"] != "ok" for r in rows)}
    (output / "matrix_status.json").write_text(json.dumps(status, indent=2) + "\n")
    write_record(root)
    check(status["failed_runs"] == 0, "E2 includes failed runs; preserved in raw CSV")
    return rows


def write_record(root):
    points = selected_loads(root)
    load_groups = read_csv(root / "load_characterization/aggregated.csv")
    text = ["# Stage 4: E2 constant nominal capability experiment", "",
        "E1/Stage 3 is preserved separately in `../processing_heterogeneity/`. No E1 CSV is merged or overwritten.",
        "", "## A. Load characterization", "",
        "Only global Poisson arrival rate changes. Factors are all 1.0. Each rate uses random and all seeds 1..20.",
        "", "| Rate | Mean latency | Mean p95 | Mean max queue | Mean drops | Mean throughput | Mean horizon |",
        "| --- | --- | --- | --- | --- | --- | --- |"]
    for group in sorted(load_groups, key=lambda row: float(row["arrival_rate"])):
        values = [group["arrival_rate"]] + [f"{float(group[key + '_mean']):.6g}" for key in
            ("mean_latency", "p95_latency", "max_queue_length", "dropped_invocations", "throughput", "observation_window")]
        text.append("| " + " | ".join(values) + " |")
    text += ["", "Operating points were selected from these observations before E2 scheduler comparisons:", ""]
    for point in points:
        text.append(f"- **{point['load_level']}**, rate {point['arrival_rate']}: {point['evidence']}")
    text += ["", "The seed-1 run at every coarse rate was repeated: submitted-input and event-trace hashes "
             "and all deterministic metrics matched. All 160 characterization runs succeeded. No production "
             "change was required. This is an empirical load classification, not a target utilization assumption.",
             "", "## B. Constant-capability control", "",
             "Workers 0..255 are class A; 256..511 class B, fixed for every run. H0=1/1, H1=0.9/1.1, "
             "H2=0.75/1.25, H3=0.5/1.5. Python configuration checks, the C++ observer, and all 512 "
             "worker records verify the arithmetic mean factor is 1.0 at every level. Each worker retains "
             "1 core / 4096 MB / 200 MB and functions retain 0.2 cores / 64 MB / 5 MB.",
             "", "Processing factors are synthetic normalized service rates. Duration is reference service "
             "time divided by factor, without mutating the reference. This is not a validated CPU model.",
             "", "## C. Smoke", ""]
    if (root / "smoke/raw.csv").exists():
        text += ["| Load | H | Mean latency | p95 | Completed | Dropped | Max queue | A executions | B executions |",
                 "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for row in read_csv(root / "smoke/raw.csv"):
            text.append("| " + " | ".join(row[key] for key in ("load_level", "heterogeneity_level",
                "mean_latency", "p95_latency", "completed_invocations", "dropped_invocations", "max_queue_length",
                "executions_class_A", "executions_class_B")) + " |")
        text += ["", "H0 trace and workload hashes matched Stage 4A exactly at medium and high load. "
                 "H0/H3 input hashes matched, only factors differed, and both classes executed work."]
    text += ["", "## D. Matrix status", ""]
    if (root / "e2/matrix_status.json").exists():
        text.append((root / "e2/matrix_status.json").read_text().strip())
        groups = read_csv(root / "e2/aggregated.csv")
        text += ["", "## E. Aggregate outcomes", "", "Each cell is an across-seed mean; n=20 per complete group.", "",
            "| Scheduler | Load | H | Mean latency | Mean p95 | Completed | Dropped | Max queue | Throughput |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for row in groups:
            values = [row["scheduler"], row["load_level"], row["heterogeneity_level"]]
            values += [f"{float(row[key + '_mean']):.6g}" if row[key + '_mean'] else "" for key in
                       ("mean_latency", "p95_latency", "completed_invocations", "dropped_invocations", "max_queue_length", "throughput")]
            text.append("| " + " | ".join(values) + " |")
        text += ["", "## F. Paired contrasts", "",
            "`e2/paired_differences.csv` separately reports Hx(seed)−H0(seed), grouped by scheduler/load/H, "
            "with mean, sample SD, median and 95% Student-t intervals. Raw per-seed rows remain in `e2/raw.csv`.",
            "", "## G. DESCRIPTIVE scheduler ordering", "",
            "`e2/descriptive_rankings.csv` reports mean-latency and p95 ordering for every load/H, including "
            "changes from H0 and from the preceding H level. Exact ties use `=`; small differences are "
            "not treated as statistical evidence. No ordering is produced for incomplete groups."]
    else:
        text.append("Full E2 matrix has not started.")
    text += ["", "## Measurement, inference and reproduction", "",
        "Baseline: released Case Study B1 zero-attack-intensity condition. 512 workers, 200 tenants × "
        "20 functions, 20,000 arrivals, exponential reference service mean 100, batch 5,000, step 5, "
        "cold/warm delays 10/1 (runner constants, absent from base config), idle timeout 60, queue "
        "capacity 20, no prewarming. The attack wrapper remains enabled at zero intensity. Only rate "
        "changes in 4A, and only factors change within each seed/scheduler/load E2 comparison.",
        "", "Seeds are exactly 1..20, matching the released methodology. Scheduler uses seed; workload "
        "uses seed+1; the inert attack wrapper uses seed+2. Canonical full-precision actual submitted "
        "invocation inputs are hashed and checked across all scheduler/H combinations at each load/seed. "
        "Raw metrics include engine horizon, observed completion horizon, subprocess runtime, per-class "
        "execution counts/occupancy, and time-weighted queue occupancy. Occupancy is simulated concurrent "
        "invocation count per worker, not measured CPU utilization. Per-worker placement counts and "
        "class factors are retained in workers.csv. Queue area is integrated from existing queue/dequeue "
        "events; queues must drain. No production instrumentation or scheduler was changed.",
        "", "Latency covers completions only; report drops and completed counts alongside it. P95 uses "
        "floor(0.95*(n−1)), as in Kumo. Throughput=completed/(last completion−first arrival), excluding "
        "idle cooling. Statistical summaries use sample SD and t(0.975,19)=2.093024054408263, CI=mean ± "
        "t*SD/sqrt(20). Incomplete groups get no CI. Paired differences use the same seed. No significance "
        "test or multiple-comparison inference is claimed. Runtime is nondeterministic and excluded from "
        "repeatability equality checks.",
        "", "One-command reproduction: `bash experiments/run_constant_capability_heterogeneity.sh --output "
        "/path/to/new-directory`. Existing phase directories are refused. `--phase load`, `smoke`, and "
        "`matrix` allow explicit gates; default `all` runs them sequentially and prints load/smoke evidence "
        "before the full matrix. Sources for each executed phase are snapshotted with hashes. The "
        "production build and all 15 standalone tests run before characterization and again before smoke. "
        "Existing registry comment warnings, the documented engine lifetime issue and B1 function-ID "
        "overlap remain unchanged. E1 outputs and sources are retained. Compression changes only observer "
        "artifacts; hashes refer to uncompressed evidence.",
        "", "## H. Research interpretation", "",
        "**VERIFIED OBSERVATIONS:** See empirical load regions, raw rows, aggregate contrasts and "
        "descriptive orderings. Report failures and drops separately; a dropped invocation is an observed "
        "system outcome, not automatically a failed simulator run.",
        "", "**INTERPRETATION:** E1 reduced mean factor while increasing heterogeneity. E2 keeps nominal "
        "mean factor at 1.0. This controls arithmetic mean service rate, not realized performance or "
        "mean execution time: averaging reciprocals is nonlinear, so balanced rates alone do not force "
        "unchanged latency. Placement, queueing, cold/warm starts and admitted work can also change.",
        "", "**NOT YET ESTABLISHED:** Real-hardware fidelity, calibrated real CPU performance, formal "
        "statistical significance, universal scheduler superiority, and generalization beyond this "
        "finite 20,000-arrival workload. Completion-only latency may improve through dropping harder "
        "work; always assess it with completion/drop counts. Descriptive order changes are not evidence "
        "of significant superiority.", ""]
    (root / "EXPERIMENT.md").write_text("\n".join(text))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("load", "smoke", "matrix", "all"), default="all")
    parser.add_argument("--output", type=Path, default=ROOT / "experiments/results/constant_capability_heterogeneity")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    check(args.jobs > 0, "jobs must be positive")
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=True)
    if args.phase in ("load", "all"):
        characterize(root, args.jobs)
        choose_operating_points(root)
        write_record(root)
    if args.phase in ("smoke", "all"):
        smoke(root, args.jobs)
        write_record(root)
    if args.phase in ("matrix", "all"):
        matrix(root, args.jobs)


if __name__ == "__main__":
    main()
