#!/usr/bin/env python3
"""Descriptive seed-level and paired summaries; Python standard library only."""
import argparse
import csv
import math
import statistics
from collections import defaultdict
from pathlib import Path

METRICS = ("mean_latency", "p95_latency", "dropped_invocations", "completed_invocations",
           "max_queue_length", "throughput")
T_975_DF19 = 2.093024054408263  # Student t, two-sided 95% CI, n=20.


def describe(values):
    if not values:
        return dict.fromkeys(("mean", "stddev", "median", "ci95_low", "ci95_high"), "")
    mean = statistics.mean(values)
    sd = statistics.stdev(values) if len(values) > 1 else None
    # Do not silently apply the df=19 critical value to an incomplete group.
    margin = T_975_DF19 * sd / math.sqrt(20) if len(values) == 20 else None
    return {"mean": mean, "stddev": sd if sd is not None else "",
            "median": statistics.median(values),
            "ci95_low": mean - margin if margin is not None else "",
            "ci95_high": mean + margin if margin is not None else ""}


def aggregate(raw_path, output_path):
    with Path(raw_path).open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    groups = defaultdict(list)
    index = {}
    for row in rows:
        key = row["scheduler"], int(row["seed"]), row["heterogeneity_level"]
        if key in index:
            raise ValueError(f"duplicate run: {key}")
        index[key] = row
        groups[row["scheduler"], row["heterogeneity_level"]].append(row)
    output = []
    for (scheduler, level), members in sorted(groups.items()):
        valid = [row for row in members if row["status"] == "ok"]
        summary = {"scheduler": scheduler, "heterogeneity_level": level,
                   "alternate_processing_factor": members[0]["alternate_processing_factor"],
                   "expected_runs": 20, "recorded_runs": len(members),
                   "successful_runs": len(valid), "failed_runs": len(members) - len(valid)}
        pairs = [(row, index.get((scheduler, int(row["seed"]), "H0"))) for row in valid]
        pairs = [(row, base) for row, base in pairs if base and base["status"] == "ok"]
        summary["paired_seeds"] = len(pairs)
        for metric in METRICS:
            values = [float(row[metric]) for row in valid if row[metric] != ""]
            if not all(math.isfinite(value) for value in values):
                raise ValueError(f"nonfinite {metric}")
            for suffix, value in describe(values).items():
                summary[f"{metric}_{suffix}"] = value
            deltas = [float(row[metric]) - float(base[metric]) for row, base in pairs
                      if row[metric] != "" and base[metric] != ""]
            for suffix, value in describe(deltas).items():
                summary[f"{metric}_paired_delta_h0_{suffix}"] = value
        output.append(summary)
    if not output:
        raise ValueError("no recorded runs to aggregate")
    with Path(output_path).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_csv", type=Path)
    parser.add_argument("aggregated_csv", type=Path)
    args = parser.parse_args()
    aggregate(args.raw_csv, args.aggregated_csv)
