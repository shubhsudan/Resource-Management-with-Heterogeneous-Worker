#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
exec python3 experiments/run_processing_heterogeneity_sweep.py "$@"
