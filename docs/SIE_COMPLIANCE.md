# SIE compliance verification — December 5, 2026

The public repository and its uploaded video were checked at commit `bb32c1eb6e27aa8c171da830a84fcf511b464c0a`. The only executable change in this follow-up includes `LICENSE` in regenerated release packages; its existing publication test now checks license preservation. Ranking and investigation behavior were unchanged.

| Organizer reminder requirement | Verified evidence |
|---|---|
| Actual SIE API calls | [`rank_with_sie`](../src/citriage/core.py) invokes `SIEClient.score()`. Fresh execution recorded **6 successful score operations**, not embeddings or a mocked transport |
| README names the model and its purpose | `cross-encoder/ms-marco-MiniLM-L-6-v2` orders already-supported CI test candidates; the approved verifier executes that order |
| Video visibly shows SIE working | The published MP4 was decoded in full without errors. **01:02–01:24** shows the model, SDK, HTTP 200, scores, stable candidate and failure-record IDs, and changed ordering. A second inspected frame at **01:55** shows the approved test execution |

![Scoring frame decoded from the published MP4 at 01:12](../submission/compliance-2026-12-05/sie-video-72s.png)

The [four-minute video](../submission/final/demo/ci-triage-demo.mp4) is explicitly labeled **CAPTURED OUTPUT REPLAY / NOT LIVE**. It reconstructs genuine captured output with reading pauses. It is not presented as a fresh screen recording. SHA-256: `cc38b95b77e72217140099c13923ad1f22246603af4a7bdb591d6254e811ca47`; 240 seconds, 1920×1080. This matches the published frame manifest and original publication checksum list. Acceptance of its hosting format still depends on the undiscovered final submission portal.

## Fresh execution

Python **3.12.16**, SDK/server **0.11.3**, local CPU endpoint `http://127.0.0.1:18080`, model revision `c5ee24cb16019beea0893ab7796b1df96625c6b8`. Public cached weights were used with Hugging Face offline mode and implicit tokens disabled. The SDK explicitly forbids remote execution and sends no Authorization header.

- **109/109 tests passed**, zero failed or skipped, including actual inference, actual connection refusal, invalid-response handling, all three container workflows, integrity and approval checks. The separately captured collection lists all 109 test IDs. The suite took **36.70 seconds**; host pytest peak RSS was **82,771,968 bytes**, excluding the separate SIE server and containers.
- The CLI `demo-agent --mode sie --approve` reproduced **3/3 independent upstream jobs**: basetemp, terminal and collection. Their pinned checkout SHAs, exact executed commands, observed output, exceptions, timings and integrity receipts are saved in the [fresh evidence folder](../submission/compliance-2026-12-05/verification.json).
- The CLI blocked **6/6 unsafe requests**, executed zero unsafe commands, and returned **insufficient evidence** for the clearly controlled no-selector case.
- **6 successful score operations**: one initial analysis, three from the full suite, and two from the CLI demo. Collection has one eligible module and needs no reranking call. The cold analysis retained **three HTTP 503 retries** while the model loaded before HTTP 200; its SDK operation took **15,794.149 ms** including waiting. Warm demo operations took **119.899 ms** and **108.042 ms**. This tiny sample is not a new latency benchmark.
- All **264 original publication checksums** passed before edits. The three current incident manifests and saved verified reproduction results were revalidated. The new public reports preserve model inputs, scores and upstream identities while redacting local paths; original/published hashes are recorded in their redaction ledger.

Read [verification.json](../submission/compliance-2026-12-05/verification.json), [cold request and retries](../submission/compliance-2026-12-05/analysis-cold.json), [basetemp plan, scores and execution](../submission/compliance-2026-12-05/pytest-basetemp/report.json), [terminal report](../submission/compliance-2026-12-05/pytest-terminal/report.json), [collection report](../submission/compliance-2026-12-05/pytest-collection/report.json), [server score requests](../submission/compliance-2026-12-05/server-score-requests.txt), and [test output](../submission/compliance-2026-12-05/tests.txt).

## Reproduce

Start from a Git checkout and Python 3.12 environment, using the [installation instructions](../README.md#quick-start). Install the optional local engine:

```bash
python -m pip install -e '.[test,sie]'
HF_HOME="$PWD/.hf-cache" HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
  OMP_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false SIE_IPC_SOCKET_PATH=.sie.sock \
  sie-server serve --host 127.0.0.1 --port 18080 --device cpu \
  --models cross-encoder/ms-marco-MiniLM-L-6-v2 --no-tracing
```

The first provision downloads public model weights; wait for the model to load. In another terminal with the same environment active, the inference-only demonstration requires no Docker and fails if actual required scoring is absent:

```bash
make demo-sie PYTHON=.venv/bin/python
```

With Docker running, this one command prepares the pinned trusted images and performs all three real investigations, approval-bound execution, safety checks and uncertainty demonstration:

```bash
citriage demo-agent --mode sie --approve --prepare
```

Preparation downloads pinned dependencies; test execution is offline in restricted disposable containers. If images are already prepared, omit `--prepare`, as in this verification. Run the complete suite with `CITRIAGE_LIVE_SIE=1 CITRIAGE_AGENT_E2E=1 make test PYTHON=.venv/bin/python`. Keep these operations sequential so another preparation cannot alter the Git index while a verification checks it.

## Contribution and limits

SIE performs pairwise cross-encoder scoring of the failure query and each supported test/evidence candidate. Stable test IDs and failure-record IDs survive the API round trip. Validated scores order candidates within evidence tiers; returned ordering becomes the actual bounded execution plan. Unsupported relationships, candidate substitutions and invalid scores are rejected. Service failures retain the deterministic plan with an explicit fallback reason. This is consequential ranking, rather than an unused model call.

The preserved [November 30 comparison](FINAL_AUDIT.md#final-measured-comparison) found two accepted orders changed and executed, but **candidate recall stayed 6/6 and top-three incident hits stayed 3/3 in both modes**. No accuracy or speed lift is claimed. The default remains deterministic because the small dataset already names its failing tests, making semantic ranking overhead unnecessary in the common case. SIE is useful when semantic ordering among eligible evidence candidates matters; a benefit for unseen-test discovery remains unproven. Three independent jobs in one project do not establish general accuracy. These investigations reproduce symptoms, without establishing a root cause or applying a fix.

The [current official Cookbook self-hosting guide](https://github.com/superlinked/cookbook/blob/main/SELF_HOSTING.md), rechecked December 5 at blob `0a1634f6bc506dbb6d04edcaceef2d3220d4f685`, permits a local server without an API key and specifies Python 3.12 for SIE Local. No hosted API key or Kiro credits are required. Kiro is an optional development tool, not part of this agent's runtime. No credits were redeemed and no personalized link is included.

The repository is public with an MIT license and Superlinked republication permission. The confirmed deadline is **December 7, 2026, 11:59 PM IST**. Team **tracetriage** submitted through the official Geek Space form on **December 5, 11:16 AM IST**; reopening the entry confirmed its stored answers and Submitted status. [Receipt record](../submission/receipt-2026-12-05.json). The earlier verification snapshot remains unchanged and describes its pre-submission observation time. The form accepted the repository and demo URLs; no particular video platform or PPT was mandatory. This records receipt, not judging approval of the demonstration.
