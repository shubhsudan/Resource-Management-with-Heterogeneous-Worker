# Upstream attribution

This coursework extends [Kumo: A Security-Focused Serverless Cloud Simulator](https://github.com/weishao-sec/kumo), credited in the original license to Wei Shao, Khaled Khasawneh, Setareh Rafatirad, Houman Homayoun, and Chongzhou Fang, copyright 2026.

The working project came from the public fork [shubhsudan/kumo](https://github.com/shubhsudan/kumo). Its base revision, [`d506d2189bf2e726ef86d273705253bc9bf2c013`](https://github.com/weishao-sec/kumo/commit/d506d2189bf2e726ef86d273705253bc9bf2c013), was verified against upstream. The source and license at that exact revision are bundled under `upstream/`; this repository starts with a fresh commit and does not inherit upstream commit history. No equivalence to an unavailable `v1.0-ccgrid2026` tag is asserted.

The original `LICENSE` is included without modification. The original README is preserved as `docs/UPSTREAM_README.md`; its relative `ARTIFACT.md` reference resolves to the repository-root file. The upstream artifact documentation cites IEEE CCGRID 2026 and [DOI 10.5281/zenodo.18635971](https://doi.org/10.5281/zenodo.18635971). This attribution records the upstream documentation; the submission audit did not independently reproduce that paper.

The extension adds normalized worker processing factors, baseline/extension tests, and Stage 3–4 experiment infrastructure. Scheduler implementations, workload generators, metrics code, and resource-admission logic are inherited. Submission preparation added documentation, integrity checks, and a smoke wrapper; it did not change simulator code. The reference-loader adaptation is recorded in `submission/PACKAGING_CHANGES.json`.
