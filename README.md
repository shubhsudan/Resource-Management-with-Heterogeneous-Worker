# Resource Management with Heterogeneous Worker

CMPE 789 Cloud Computing project by Shubh Sudan. This project extends [Kumo](https://github.com/weishao-sec/kumo), a serverless cloud simulator, to study how differences in worker processing capability affect latency and scheduler comparisons.

## Contribution

The original execution interval equals the invocation's reference service time. The extension introduces a positive, normalized processing factor for each worker:

$$T_{\mathrm{execution}} = \frac{T_{\mathrm{service}}}{P_w}$$

A factor of 1 preserves the original duration; 0.5 doubles it; 2 halves it. Processing capability is independent of CPU and memory capacity. Existing scheduling algorithms remain unchanged.

## Study and results

| Stage | Purpose | Evidence |
| --- | --- | --- |
| 1 | Establish the original execution-time behavior | Deterministic baseline test |
| 2 | Implement and validate processing factors | Duration, configuration, and invalid-input tests |
| 3 | Vary slower-worker factors | 320 runs: four schedulers, four factor levels, 20 seeds |
| 4 | Hold mean processing factor at 1 across four loads | 1,280 main runs, plus 160 load-characterization runs |

The recorded Stage 3 results show H3 mean latency increasing by approximately 45–47% and average per-run P95 by 57–59% relative to H0. Stage 4 shows higher H3 mean latency in all 16 scheduler–load comparisons. These are sensitivity results for a synthetic model, not evidence of improved hardware accuracy or a universally better scheduler.

Compact per-run CSVs, aggregates, reports, and provenance are included in [`experiments/results/`](experiments/results/). The approximately 5.5 GB of detailed traces and generated files are excluded and can be regenerated.

## Run

Requires a C++17 compiler, Make, and Python 3.9+. Clone the repository for full experiment reproduction; the original baseline source is bundled.

```sh
git clone https://github.com/shubhsudan/Resource-Management-with-Heterogeneous-Worker.git
cd Resource-Management-with-Heterogeneous-Worker
make -B
mkdir -p results
./kumo_experiment configs/example.cfg
python3 submission/verify_results.py
```

See [`RUN.md`](RUN.md) for tests, smoke checks, full reproduction, dependencies, and output locations.

## Validation and limits

The submission audit rebuilt the simulator and all 15 standalone tests successfully and reproduced the stored aggregates exactly. **AddressSanitizer detects an existing heap-use-after-free in the engine.** It remains unchanged. Other limitations include unchecked scheduling-decision success, the inherited B1 function-ID overlap, and toolchain-dependent random distributions. No Stage 5 work is included.

See [`docs/AUDIT.md`](docs/AUDIT.md) for actual test outcomes and [`docs/EXCLUSIONS.md`](docs/EXCLUSIONS.md) for submission scope.

## Attribution

Based on Kumo by Wei Shao, Khaled Khasawneh, Setareh Rafatirad, Houman Homayoun, and Chongzhou Fang, from upstream revision `d506d2189bf2e726ef86d273705253bc9bf2c013`. The original [MIT license](LICENSE), copyright notice, and baseline source are preserved. See [`docs/ATTRIBUTION.md`](docs/ATTRIBUTION.md).

ChatGPT assisted with research and visual mapping. OpenAI Codex assisted with implementation, testing, experiments, and submission preparation.
