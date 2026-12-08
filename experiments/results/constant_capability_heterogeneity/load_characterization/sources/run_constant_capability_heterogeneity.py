#!/usr/bin/env python3
"""Stage 4A characterization followed by gated E2; preserve E1 results."""
import argparse
import concurrent.futures
import csv
import json
from pathlib import Path

from constant_capability_common import (
    ROOT, SEEDS, RATES, SCHEDULERS, LEVELS, FIELDS, METRICS, check, run_one, retain,
    read_csv, write_csv, snapshot, validate, sha,
)
from aggregate_constant_capability import aggregate


def execute(output, tasks, jobs, experiment):
    rows = []
    pairing = {}
    with (output / "raw.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            for result in pool.map(lambda task: run_one(output, *task, experiment=experiment), tasks):
                row, directory = result
                if row["status"] == "ok":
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("load",), default="load")
    parser.add_argument("--output", type=Path, default=ROOT / "experiments/results/constant_capability_heterogeneity")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    check(args.jobs > 0, "jobs must be positive")
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=True)
    characterize(root, args.jobs)


if __name__ == "__main__":
    main()
