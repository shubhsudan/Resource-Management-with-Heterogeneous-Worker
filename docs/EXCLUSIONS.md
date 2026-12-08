# Submission contents and exclusions

The GitHub repository is the requested submission artifact. No 5.5 GB ZIP is produced. The reviewed source tree is about 1.9 MB before Git compression (final size is recorded in the publication report).

Included: complete simulator source; all original configs, tests, plotting scripts and build files; Stage 1–4 additions; per-run summary CSVs; aggregate CSVs; experiment reports; metadata, hashes and patches; the original MIT license and a verified upstream baseline source snapshot. The small Stage 4 phase source snapshots are retained because earlier phases used earlier observer scripts; their manifests document that provenance.

Excluded from the published tree:

- Detailed `experiments/results/*/runs/` invocation inputs, traces, worker logs, and per-run configs; they account for most of the approximately 5.5 GB. Reproduction regenerates them.
- Generated reference-run evidence, historical validation logs/traces, compiled executables, `experiments/.build/`, Python caches, temporary outputs, and macOS `.DS_Store` files.
- `experiments/analyze_stage5.py` and all `experiments/results/stage5_analysis/` material: outside the requested Stage 1–4 scope.
- The original checkout's `.git` directory and local Git configuration. Upstream commit history is excluded; the baseline source needed for reproduction is included instead.
- Unrelated sibling directories, papers, presentations, other projects, and local account/authentication files.

Production source, tests, configurations, result CSVs, metadata, and historical phase snapshots are unchanged. The current reference loader reads the bundled upstream snapshot instead of using inherited Git history; this packaging adaptation is recorded in `submission/PACKAGING_CHANGES.json`. The root README is new; the prior README is preserved. New submission checks and documentation are explicitly under `submission/` and `docs/` (plus `RUN.md` and `.gitignore`).

Historical reports saying bulky evidence is “retained locally” refer to the original working project. The public repository contains compact results and reproduction scripts, not those traces. Historical audit JSON files report earlier checks; current checks are identified in `docs/AUDIT.md`. Synthetic tenant/user/invocation IDs in experiment data are simulator identifiers.
