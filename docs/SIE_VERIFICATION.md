# Stage 2 — verified local Superlinked inference

This is the preserved Stage 2 measurement. [Stage 3](AGENT_VERIFICATION.md) supersedes its implementation with a complete investigation workflow. The historical `SOURCE_SHA256SUMS` should be checked against the exact [Stage 2 source snapshot](../evidence/agent/stage2-source.tar.gz), whose seventeen source/configuration files all match it. Differences against the current Stage 3 source are expected. The original scoring evidence is unchanged.

Verified November 30, 2026. All work and saved evidence are in this separate competition repository. No push, publication or submission occurred.

## Installation and model identity

The installed `sie-sdk` and `sie-server[local]` versions are **0.11.3**. Python is **3.12.16**, on macOS Apple Silicon, using CPU inference with two OpenMP threads. The local server actually ran at `http://127.0.0.1:18080`. It loaded `cross-encoder/ms-marco-MiniLM-L-6-v2`, revision **`c5ee24cb16019beea0893ab7796b1df96625c6b8`**, with maximum sequence length 512. The revision comes from the running server's model metadata, not an assumed Hugging Face `main` revision. Model file digests and the installed dependency snapshot are saved with the evidence.

The current [official Cookbook](https://github.com/superlinked/cookbook), its [self-hosting guide](https://github.com/superlinked/cookbook/blob/main/SELF_HOSTING.md), the scoring recipe and installed SDK interfaces were checked. Cookbook commit **`763880414deb60b21a098c91b90bc2070f23870d`** and document digests are recorded in [sources.json](../evidence/sie/sources.json). Version sources are [SDK 0.11.3](https://pypi.org/project/sie-sdk/0.11.3/) and [server 0.11.3](https://pypi.org/project/sie-server/0.11.3/).

No hosted API key was required or supplied. Public weights require an initial download. The server was started with SIE and Hugging Face token variables removed, implicit Hugging Face authentication disabled, and a project-local model cache. Scoring requests used `api_key=""`, `remote="forbid"`, no environment proxies and no redirects. The checked [README setup](../README.md#local-superlinked-sie) pins both packages and primes the exact model revision. The server was stopped after the final outage check. Restart it before a fresh live demonstration.

## Meaningful decision path

1. Parse a saved pytest log or JUnit artifact. Preserve the source digest, line or testcase locator, selector, exception and stable evidence record ID.
2. Admit candidates using exact observed selector, historical selector or supported path relationships. Text similarity alone remains ineligible. Dated history must predate the supplied CI time. Global multi-failure tracebacks do not establish a relationship between every failure and every path.
3. Build a bounded query from parsed failures, excluding job cleanup text. Send at most 24 supported candidates to **`SIEClient.score()`**. Each candidate carries `TEST-<selector SHA-256 prefix>`, its selector, evidence tier, original record IDs and bounded evidence text. Request/response serialization uses the actual SDK's MessagePack protocol.
4. Require one finite numeric score for each submitted ID, no duplicates or unknown IDs, and the expected model. Sort first by evidence tier, then descending SIE score, then selector for ties. Unscored candidates retain their deterministic tail order. No model output can create a selector or source relationship.
5. Return the first three candidates and their original citations. In the real-incident verifier, permit only a permutation of the manifest's fixed selector allowlist. The restricted container must confirm it executed that exact order. It then compares observed selectors and exceptions with archived CI evidence and rechecks source identities.

SIE therefore changes an actual prioritization decision. It is neither an unused embedding call nor a substitute for source validation. `pytest-basetemp` moved its subprocess variant first. `pytest-terminal` moved its X-xpassed variant first. Both changed orders were executed by fresh restricted containers. All selected failures reproduced.

## Comparison protocol and denominators

The [frozen comparison](../evidence/sie/comparison.json) uses the unchanged Stage 1 incidents, unchanged controlled fixtures and separately labeled partial incident. No new favorable case was created. Each mode receives identical evidence and supported candidates. One warmup per case precedes **21 measured repeats** per mode. Mode order alternates across repeats. Orders and citations were stable in every sampled repetition.

Candidate recall counts locally verified target selectors present anywhere in the supported candidate set. Top-one/top-three count **incidents with at least one target in the first one/three positions**. These are prioritization hits for failures already named in CI, not prediction of an unknown failing test. A collection-error module is one target, not an executed test function. Controlled outcomes and a partial upstream reproduction have separate denominators.

| Cohort | Cases and targets | Candidate recall, deterministic / SIE | Top-one hits | Top-three hits | Abstentions | SIE changed order |
|---|---|---|---|---|---|---|
| Accepted authentic CI | 3 jobs, 5 failing nodes + 1 collection module | 6/6 / 6/6 | 3/3 / 3/3 | 3/3 / 3/3 | 0/3 / 0/3 | 2/3 cases |
| Existing owned controlled cases | 3 cases, 3 known target nodes | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 | 0/3 / 0/3 | 0/3 cases |
| Exploratory partial upstream incident | 1 job, 2 reproduced targets; third reported failure passed locally | 2/2 / 2/2 | 1/1 / 1/1 | 1/1 / 1/1 | 0/1 / 0/1 | 1/1 cases |

The accepted cohort has two relevant candidates promoted and two demoted. The exploratory case has one promoted and one demoted. These are swaps within already-supported failing tests, not evidence that one failure matters more. In the partial case the third, locally passing selector remained third. It is retained as a passing or unconfirmed pick in the report and excluded from the accepted incident count.

These cohorts contain positive incident cases, so their zero abstentions do not measure false-positive behavior on unrelated changes. Unsupported evidence and honest abstention are checked separately by the automated negative tests.

## Latency and actual calls

All figures below are local wall-clock measurements. Ranking includes saved-log loading, parsing, evidence selection and client work. Inference is the actual SDK score operation. Singleton skips are included in mixed ranking timings but excluded from inference samples. P95 uses linear interpolation.

| Cohort | Deterministic ranking median / P95 | SIE mixed ranking median / P95 | Actual score median / P95 | Measured score operations |
|---|---|---|---|---|
| Accepted CI, 63 rankings per mode | 8.861 / 15.227 ms | 42.330 / 103.937 ms | 58.544 / 88.630 ms | 42 |
| Controlled, 63 rankings per mode | 0.076 / 0.227 ms | 0.080 / 20.929 ms | 15.106 / 18.885 ms | 21 |
| Exploratory partial, 21 rankings per mode | 8.845 / 18.907 ms | 45.265 / 58.359 ms | 32.258 / 43.665 ms | 21 |

Exactly **90 successful score operations** occurred in the frozen benchmark interval. This comprises **84 measured**, **4 warmup**, and **2 additional verification** scores. The singleton collection case and two controlled singleton plans skip inference. Both client HTTP-200 evidence and 90 corresponding server access-log lines are saved. Model metadata GETs, SDK tests and smoke/demo calls outside this interval are excluded from 90. `sie.calls` counts validated successful score operations. `http_attempts` records HTTP responses, including unsuccessful provider responses when present. A refused connection produces no HTTP response and zero successful inference calls.

Each successful trace records the model name, input text, stable IDs, source record IDs, returned scores and ordering, final plan, SDK version, score latency, HTTP status, request-byte digest, remote-forbidden header state and absence of an Authorization header. Server model metadata and cached weights hashes identify the model used for this run.

## Fresh end-to-end verification

Each accepted incident was diagnosed and executed once in each mode, **six fresh runs**. These times include log-to-plan work, Docker launch, fixed pytest execution, source validation and receipt parsing. Image builds are excluded.

| Incident | Deterministic | SIE | Independently observed result |
|---|---|---|---|
| `pytest-basetemp` | 3525.416 ms | 3396.556 ms | Both reported AssertionError variants reproduced in both orders |
| `pytest-terminal` | 3269.807 ms | 2824.931 ms | All three reported ValueError variants reproduced in both orders |
| `pytest-collection` | 1836.772 ms | 1836.588 ms | Reported IndentationError reproduced during collection in both modes |

This is one observation per case and mode, with heterogeneous workloads and host noise. It does **not** establish an end-to-end speed gain. As another workflow check, the first selected basetemp node took 0.264 seconds in deterministic order and 1.383 seconds in SIE order. The terminal first node took 0.138 and 0.129 seconds respectively. JUnit node durations exclude startup and are not wall time to the first reported failure. They offer no consistent benefit either.

The original Ubuntu CI environment differs from the pinned Debian-based Python container used on Linux amd64 emulation. Python 3.12.16, recorded runtime dependency pins, exact archived checkout source and installed pytest Python source were verified. No base/head causal comparison or fix is claimed. Provenance and full selector details remain in [Stage 1 evidence](../cases/real-ci/README.md).

## Failure handling and verification

**70 tests passed**, including an actual live model score and an actual refused loopback connection. The normal offline suite has 68 passes and two intentional live-test skips when `CITRIAGE_LIVE_SIE` is unset. Actual SDK transport tests cover missing, duplicate and unsupported candidate IDs, NaN scores, malformed score lists, wrong model identity, timeouts, remote endpoint rejection, payload caps, provenance stability and ineligible similarity-only evidence. Transport stubs are explicitly labeled and are not counted as live calls.

After stopping the actual server, the installed CLI returned the unchanged deterministic recommendations with `fallback=true`, `reason=sie_unavailable`, `used=false`, and zero successful calls. The live comparison exited nonzero and wrote no success report. A separate clean core-only installation also produced the deterministic plan with `sie_dependencies_unavailable`. The initial cold model provisioning exceeded the 30-second budget and correctly fell back. That failed attempt is retained separately, not counted as successful inference.

To verify the saved bundle, run `shasum -a 256 -c SHA256SUMS` from `evidence/sie`. To revalidate the original incident evidence, run `make audit-real PYTHON=.venv/bin/python`. To reproduce live scores, start the server and run `make demo-sie PYTHON=.venv/bin/python`. For fresh repeated measurements and container receipts, use `make compare-sie PYTHON=.venv/bin/python`. Existing evidence is never overwritten. [README setup and output handling](../README.md#local-superlinked-sie)

From the repository root, `shasum -a 256 -c evidence/sie/SOURCE_SHA256SUMS` checks the exact implementation, tests and runtime configuration used for this measurement. The bundle is a local checksum receipt, not a signed or independently notarized attestation. Its `verification.json` separates measured requests, warmups and fresh verification requests. `environment.json` records installed package versions, rather than claiming a portable cross-platform dependency lock.

## Why deterministic remains the default

Deterministic ranking is fast, independent of model availability and sufficient for these small sets of explicitly named failures. SIE's ordering is useful when several independently supported candidates share an evidence tier and semantic context can distinguish their relevance. That benefit remains **a hypothesis for a larger, independently labeled corpus**. It has not been demonstrated here. This cross-encoder is trained for passage relevance, not CI root-cause priority or failure severity. Its 512-token limit can truncate long context.

This implementation proves genuine inference participation and safe decision handling. It does not prove top-three improvement, better severity ordering, general retrieval recall, broad repository coverage, or root-cause accuracy. All three accepted jobs come from pytest. Candidate counts are only one to three. Evidence-constrained reranking cannot recover tests absent from the supported candidate pool, and only its first 24 entries are scored. No architecture change or new integration is justified by these results alone.
