#!/usr/bin/env python3
"""Build existing tests and compare ten fresh runs against the bundled results."""
import argparse
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'experiments'))
import run_processing_heterogeneity_sweep as e1
import constant_capability_common as e2
from verify_results import verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    verify()
    e2.validate(output)
    summaries = []
    archived_e1 = e2.read_csv(ROOT / 'experiments/results/processing_heterogeneity/raw.csv')
    archived_e2 = e2.read_csv(ROOT / 'experiments/results/constant_capability_heterogeneity/e2/raw.csv')
    for level in ('H0', 'H3'):
        row, directory = e1.run_one(output / 'stage3', 'random', 1, level)
        e1.check(row['status'] == 'ok', row['error'])
        old = next(r for r in archived_e1 if r['run_id'] == row['run_id'])
        for key in ('workload_sha256', 'trace_sha256', 'mean_latency', 'p95_latency',
                    'completed_invocations', 'dropped_invocations', 'max_queue_length'):
            e1.check(str(row[key]) == old[key], f'Stage 3 {level}: historical {key} differs')
        if level == 'H0':
            reference = output / 'original_reference'
            reference.mkdir()
            e1.command([e1.BUILD / 'reference', directory / 'config.cfg', reference], reference / 'run.log')
            e1.check(e1.normalized_events(directory / 'events.trace') == e1.normalized_events(reference / 'events.trace'),
                     'H0 differs from original upstream runner')
        summaries.append(dict(stage='3', run_id=row['run_id'], status='PASS', mean_latency=row['mean_latency'],
            p95_latency=row['p95_latency'], completed=row['completed_invocations'], dropped=row['dropped_invocations']))
    for load, rate in [('low', .35), ('medium', 14), ('high', 21), ('near_saturation', 28)]:
        hashes = []
        for level in ('H0', 'H3'):
            row, directory = e2.run_one(output / 'stage4', 'random', 1, load, rate, level)
            e1.check(row['status'] == 'ok', row['error'])
            old = next(r for r in archived_e2 if r['run_id'] == row['run_id'])
            for key in ('workload_input_hash', 'trace_hash', *[k for k in e2.METRICS if k != 'runtime_seconds']):
                e1.check(str(row[key]) == old[key], f'Stage 4 {load}/{level}: historical {key} differs')
            hashes.append(row['workload_input_hash'])
            summaries.append(dict(stage='4', run_id=row['run_id'], status='PASS', mean_latency=row['mean_latency'],
                p95_latency=row['p95_latency'], completed=row['completed_invocations'], dropped=row['dropped_invocations']))
        e1.check(hashes[0] == hashes[1], 'H0/H3 workload differs')
    e2.write_csv(output / 'smoke_results.csv', summaries)
    print(json.dumps({'standalone_tests': 15, 'fresh_smoke_runs': len(summaries),
                     'upstream_H0_trace_match': True, 'historical_hashes_and_metrics_match': True}, indent=2))


if __name__ == '__main__':
    main()
