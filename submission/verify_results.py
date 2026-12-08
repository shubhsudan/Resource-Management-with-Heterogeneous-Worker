#!/usr/bin/env python3
"""Validate bundled per-run CSVs and recompute every bundled aggregate offline."""
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'experiments'))
from aggregate_processing_heterogeneity import aggregate as aggregate_e1
from aggregate_constant_capability import aggregate as aggregate_e2


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def rows(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def verify():
    results = ROOT / 'experiments/results'
    schedulers = ('random', 'spread', 'helper', 'openwhisk')
    levels = ('H0', 'H1', 'H2', 'H3')
    seeds = range(1, 21)
    checks = []
    with tempfile.TemporaryDirectory(prefix='kumo-summary-check-') as temporary:
        temp = Path(temporary)
        for phase, expected in [('processing_heterogeneity', 320),
            ('constant_capability_heterogeneity/load_characterization', 160),
            ('constant_capability_heterogeneity/smoke', 4),
            ('constant_capability_heterogeneity/e2', 1280)]:
            directory = results / phase
            data = rows(directory / 'raw.csv')
            check(len(data) == expected, f'{phase}: row count')
            check(all(r['status'] == 'ok' and not r['error'] for r in data), f'{phase}: failed run')
            is_e1 = phase == 'processing_heterogeneity'
            pairing = {}
            keys = set()
            for r in data:
                key = (r['scheduler'], r.get('load_level', ''), r['heterogeneity_level'], int(r['seed']))
                check(key not in keys, f'{phase}: duplicate run')
                keys.add(key)
                check(int(r['total_arrivals']) == 20000, f'{phase}: arrivals')
                check(int(r['completed_invocations']) + int(r['dropped_invocations']) == 20000,
                      f'{phase}: invocation conservation')
                check(r['input_pairing_verified'] == 'True', f'{phase}: pairing flag')
                for metric in ('mean_latency', 'p95_latency', 'throughput'):
                    check(math.isfinite(float(r[metric])) and float(r[metric]) > 0, f'{phase}: {metric}')
                a, b = ('alternate_executions', 'normal_executions') if is_e1 else ('executions_class_A', 'executions_class_B')
                check(int(r[a]) > 0 and int(r[b]) > 0, f'{phase}: worker class missing')
                digest = r['workload_sha256' if is_e1 else 'workload_input_hash']
                pair_key = (r.get('load_level', ''), int(r['seed']))
                pairing.setdefault(pair_key, digest)
                check(pairing[pair_key] == digest, f'{phase}: input hashes differ')
                if not is_e1:
                    check((float(r['factor_class_A']) + float(r['factor_class_B'])) / 2 == 1,
                          f'{phase}: nominal capability changed')
            if is_e1:
                wanted = {(s, '', h, n) for s, h, n in itertools.product(schedulers, levels, seeds)}
                check(keys == wanted, 'Stage 3 matrix incomplete')
                generated = temp / 'e1.csv'
                aggregate_e1(directory / 'raw.csv', generated)
                check(generated.read_bytes() == (directory / 'aggregated.csv').read_bytes(), 'Stage 3 aggregate differs')
            else:
                if phase.endswith('/e2'):
                    wanted = set(itertools.product(schedulers, ('low', 'medium', 'high', 'near_saturation'), levels, seeds))
                    check(keys == wanted, 'Stage 4 matrix incomplete')
                generated = temp / phase.split('/')[-1]
                aggregate_e2(directory / 'raw.csv', generated)
                for f in generated.glob('*.csv'):
                    check(f.read_bytes() == (directory / f.name).read_bytes(), f'{phase}: {f.name} differs')
            checks.append({'phase': phase, 'rows': len(data), 'result': 'PASS'})
        for phase, raw_key, aggregate_key in [('processing_heterogeneity', 'raw_csv_sha256', 'aggregated_csv_sha256'),
            ('constant_capability_heterogeneity', 'raw_sha256', 'aggregates_sha256')]:
            audit = json.loads((results / phase / 'audit.json').read_text())
            directory = results / phase / ('e2' if phase.startswith('constant') else '')
            for filename, key in [('raw.csv', raw_key), ('aggregated.csv', aggregate_key)]:
                check(hashlib.sha256((directory / filename).read_bytes()).hexdigest() == audit[key], 'Historical digest mismatch')
    # Historical sources remain exact; the disclosed reference-loader adaptation
    # is checked separately against its current and historical source digests.
    packaging = json.loads((ROOT / 'submission/PACKAGING_CHANGES.json').read_text())
    for name, entry in packaging.items():
        check(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == entry['current_sha256'],
              f'Packaging source drift: {name}')
        check(hashlib.sha256((ROOT / entry['historical_copy']).read_bytes()).hexdigest() == entry['historical_sha256'],
              f'Historical source drift: {name}')
    for manifest in [results / 'processing_heterogeneity/source_manifest.json',
                     results / 'constant_capability_heterogeneity/e2/source_manifest.json']:
        for name, digest in json.loads(manifest.read_text()).items():
            source = ROOT / (packaging[name]['historical_copy'] if name in packaging else name)
            check(hashlib.sha256(source.read_bytes()).hexdigest() == digest, f'Source drift: {name}')
    return checks


if __name__ == '__main__':
    print(json.dumps(verify(), indent=2))
