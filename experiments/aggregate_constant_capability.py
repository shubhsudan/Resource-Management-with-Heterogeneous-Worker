#!/usr/bin/env python3
"""Seed summaries, separately paired contrasts, and DESCRIPTIVE orderings."""
import argparse
from collections import defaultdict
from pathlib import Path

from aggregate_processing_heterogeneity import describe
from constant_capability_common import METRICS, read_csv, write_csv, check


def aggregate(raw, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    rows = read_csv(raw)
    index, groups = {}, defaultdict(list)
    for row in rows:
        key = row["scheduler"], row["load_level"], row["heterogeneity_level"], int(row["seed"])
        check(key not in index, f"duplicate experiment key: {key}")
        index[key] = row
        groups[key[:3]].append(row)
    summaries, pairs = [], []
    for (scheduler, load, level), members in sorted(groups.items()):
        good = [row for row in members if row["status"] == "ok"]
        summary = dict(scheduler=scheduler, load_level=load, arrival_rate=members[0]["arrival_rate"],
                       heterogeneity_level=level, successful_runs=len(good), failed_runs=len(members)-len(good))
        paired = dict(scheduler=scheduler, load_level=load, heterogeneity_level=level)
        matched = [(row, index.get((scheduler, load, "H0", int(row["seed"])))) for row in good]
        matched = [(row, base) for row, base in matched if base and base["status"] == "ok"]
        paired["paired_seeds"] = len(matched)
        for metric in METRICS:
            for suffix, value in describe([float(row[metric]) for row in good if row[metric] != ""]).items():
                summary[metric + "_" + suffix] = value
            for suffix, value in describe([float(row[metric])-float(base[metric]) for row, base in matched
                                          if row[metric] != "" and base[metric] != ""]).items():
                paired[metric + "_delta_" + suffix] = value
        summaries.append(summary)
        if level != "H0":
            pairs.append(paired)
    write_csv(output / "aggregated.csv", summaries)
    if pairs:
        write_csv(output / "paired_differences.csv", pairs)
    rankings = []
    for load in sorted({r["load_level"] for r in summaries}):
        for metric in ("mean_latency", "p95_latency"):
            baseline = None
            previous = None
            for level in sorted({r["heterogeneity_level"] for r in summaries if r["load_level"] == load}):
                members = [r for r in summaries if r["load_level"] == load and r["heterogeneity_level"] == level]
                complete = len(members) == 4 and all(r["successful_runs"] == 20 for r in members)
                order = ""
                if complete:
                    tied = defaultdict(list)
                    for member in members:
                        tied[member[metric + "_mean"]].append(member["scheduler"])
                    order = " < ".join(" = ".join(sorted(tied[value])) for value in sorted(tied))
                if level == "H0": baseline = order
                rankings.append(dict(load_level=load, heterogeneity_level=level, metric=metric,
                    ranking_type="DESCRIPTIVE", ordering=order, complete_group=complete,
                    changed_from_H0=(order != baseline) if complete else "",
                    changed_from_previous=(order != previous) if complete and previous else ""))
                previous = order
    write_csv(output / "descriptive_rankings.csv", rankings)
    return summaries, pairs, rankings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_csv", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    aggregate(args.raw_csv, args.output_directory)
