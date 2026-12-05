Workflow: A developer investigates failed CI, reads logs, chooses a rerun plan and checks whether the reported failure reproduces.
Input: Authentic saved pytest logs or JUnit XML, a verified tested commit, pinned source/dependencies and optional dated failure history.
Action: Validate provenance, inspect code and diff evidence, rank supported tests with local SIE, request approval and execute allowlisted tests in a restricted container.
Proof: Recorded commands, exit codes, original selector/exception matches, source and index integrity checks, artifact checksums and a versioned diagnosis audit. No fix is claimed.

# CI Failure Triage Agent — Infer-a-Thon / Agentic Engineering

## Problem, users and differentiation

This prototype serves a developer who has an archived failing CI job and needs a defensible reproduction, including an honest explanation when verification is blocked. The completed job is a verified incident investigation, not an automatic code repair.

| Existing category | Typical job | This prototype's focus |
|---|---|---|
| [GitHub Actions logs](https://docs.github.com/en/actions/how-tos/monitor-workflows/use-workflow-run-logs) | View, search and download job output | Bind that output to the commit actually checked out, then execute a bounded reproduction and retain source/output integrity receipts |
| [pytest-testmon](https://www.testmon.org/) | Select tests affected by changes using recorded code/test dependencies | Investigate failures already observed in real CI, compare original symptoms with an isolated rerun, and report uncertainty rather than broad predictive coverage |
| [General coding agents](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-on-github) | Plan changes, edit code, run checks and assist with repository work | Fixed tools, a manifest-bound selector allowlist and no patch or shared-branch tool; prioritize auditable reproduction over autonomous repair |

These are differences in scope, not a comparative accuracy or product superiority claim. The current evidence covers three independent pytest jobs, not arbitrary repositories.

## Technical architecture and control flow

`cli.py` receives a case ID. `investigation.py` validates the source, dispatches bounded tools, inspects archived code and diff evidence, creates the plan, checks approval and determines the diagnosis. `core.py` parses evidence and uses actual `SIEClient.score()` results to order eligible candidates. `incidents.py` and `incident_runner.py` prepare and run the pinned container recipe and compare observations. `agent_evaluation.py` and `sie_evaluation.py` retain separately labeled benchmark cohorts.

```mermaid
flowchart LR
  A[Saved CI job] --> B[Verify source and checkout SHA]
  B --> C[Parse and retrieve cited evidence]
  C --> D[Deterministic eligibility and SIE ordering]
  D --> E[Bounded plan]
  E --> F{Explicit approval}
  F -->|Missing| G[Stop and save audit]
  F -->|Granted| H[Allowlisted offline container tests]
  H --> I[Compare failures, environment and integrity]
  I --> J[Diagnosis and checksum-addressed outputs]
```

SIE is a cross-encoder reranker over supported test/evidence pairs. Its scores changed two accepted test orders and the verifier executed those orders. Evidence tiers and stable record IDs remain authoritative. The measured candidate recall and top-three hits did not improve, so deterministic ranking remains the default. This small set of already-named failures does not establish SIE's benefit for unseen-test discovery.

## Project and submission status

**Submitted:** team **tracetriage**, solo, Agentic Engineering, through the official Geek Space form on **December 5, 2026, 11:16 AM IST**. The portal displayed "Response submitted. Thanks for taking part." Reopening the entry without the success-query parameter confirmed the saved answers and **Submitted** status. [Submission receipt record](submission/receipt-2026-12-05.json) · [Official account entry](https://spaces.geekroom.co.in/hackathons/infer-a-thon-superlinked/submit) (sign-in required). The submitted source/demo commit is `85be3ce24ab4bf93099860513963d95a751f6aa7`. Contact details are omitted from this public record.

**December 5 verification:** **109/109 tests** passed with live SIE and container checks enabled; the actual CLI demo reproduced **3/3 real incidents**, blocked **6/6 unsafe requests** and abstained on the controlled uncertainty case. Six successful SIE scoring operations and three cold-start retry responses are saved in the [fresh evidence](docs/SIE_COMPLIANCE.md). Immediately before submission, all **286** existing publication checksums passed and all three saved incident reproductions revalidated. The preserved November 30 fresh-install comparisons contain **138 successful scoring operations** and twelve container replays; those benchmark results have not been relabeled as new measurements. Submission preceded the organizer's confirmed **December 7, 2026, 11:59 PM IST (18:29 UTC)** deadline.

This is a fresh competition-oriented codebase started November 30, 2026, **not copied from ChangeLens practice code**. The official [Infer-a-Thon brief](https://docs.google.com/document/d/1WWQrRUKV_aTIXQmEFK6JAyJlaMu_EO0FhKWhgwlS-L8/edit) permits your own Agentic Engineering workflow but requires SIE and three real end-to-end cases, a measured result, and a blocked unsafe action or honest abstention.

Stage 1 now includes **three independently archived public CI incidents**, reproduced at their logged merge SHAs. Two cases reproduce five failing pytest nodes. The third reproduces a source `IndentationError` during collection. Each has original logs, exact dependency pins, source archives, local test output and integrity receipts. [Incidents and one-command audit](cases/real-ci/README.md)

Stage 3 now provides the complete bounded investigation workflow. **105 tests passed** with live SIE and container integration enabled. All three accepted real incidents reproduced in both benchmark modes. Six unsafe requests were blocked, and an uncertainty case refused to invent a diagnosis. The two fresh benchmarks recorded **138 successful score requests**. [Current verification, timing, memory and limitations](docs/AGENT_VERIFICATION.md)

Stage 2 independently verified **local Superlinked SDK/server 0.11.3** and 90 successful score requests in its original comparison. Its evidence is preserved. SIE changes two supported incident test orders, but candidate recall and top-three hits remain unchanged. Deterministic ranking remains the default. [Stage 2 results](docs/SIE_VERIFICATION.md)

The separate `demo` and `benchmark` commands use **controlled faults in a tiny owned fixture**. Their metrics describe those fixtures. Check [submission gate](docs/SUBMISSION_GATE.md) before presenting or submitting.

## SIE proof for reviewers

The [four-minute demo](submission/final/demo/ci-triage-demo.mp4) visibly shows real SIE scoring at **01:02–01:24**: model, SDK, HTTP 200, scores, stable source-record IDs and the changed test order. It is a captioned replay of genuine captured outputs, not a live screen recording. The published MP4 was independently decoded and its checksum verified on December 5. [Decoded scoring frame](submission/compliance-2026-12-05/sie-video-72s.png)

The model is **`cross-encoder/ms-marco-MiniLM-L-6-v2`**. The actual [`SIEClient.score()` call](src/citriage/core.py) ranks already-supported candidates; its returned order becomes the investigation's approved execution plan. It cannot introduce unsupported tests or override evidence tiers. [Fresh scoring receipts, tests, reproduction command and limitations](docs/SIE_COMPLIANCE.md)

Local SIE requires **no hosted API key or Kiro credits**. Kiro is not a runtime dependency. No redemption link is included in this repository.

## License and republication

Original project materials are available under the [MIT License](LICENSE). Third-party source archives, CI logs and other upstream material retain their existing terms; see the [third-party notices](docs/THIRD_PARTY_NOTICES.md).

Superlinked has permission to republish this project as an example.

This permission covers the project's original code, demo and showcase materials. It does not grant additional rights to third-party material.

## Quick start

Python 3.11+ for offline use. **Python 3.12.16 was verified with the pinned local SIE SDK/server**. Run all commands from this project directory. Installation needs internet access for dependencies:

Use a Git checkout for the workspace-index audit. The prepared release ZIP includes its own clean local Git repository. A source-only archive without Git metadata needs a local baseline initialized before the agent's Git inspection can complete.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'
make check
```

The offline setup needs no credentials. `make check` runs focused unit tests, a controlled replay benchmark, and a three-case safe execution demo. To run a single command:

```bash
citriage demo
```

Audit the three authentic incidents and their saved reproduction results with one command.

```bash
make audit-real PYTHON=.venv/bin/python
```

Use `make reproduce-real PYTHON=.venv/bin/python` for fresh execution with Docker. Image preparation downloads the pinned dependencies. Tests run with network access disabled, no host mounts, and fixed resource limits. All output goes into a new result directory. [Execution procedure and environment differences](cases/real-ci/README.md)

The demo separately introduces shipping, surcharge, and pickup faults in throwaway copies of **our own** fixture, observes the failing tests, and uses the approved verifier to rerun them. It then proves the unsafe selector `../../etc/passwd` is blocked. The checked-out source and index are not changed.

## Complete investigation workflow

Inspect a real archived incident without executing its tests. The report includes source/SHA validation, exceptions and traceback frames, source excerpts, archived Git diff fragments, prior-history lookup, candidate citations, a bounded plan and an approval step.

```bash
citriage analyze pytest-basetemp
# Use the running local SIE server for actual ranking:
citriage analyze pytest-basetemp --mode sie
```

Approve only the trusted pinned recipe and selected tests. `--prepare` builds the image first when needed. It downloads dependencies during preparation. Test execution runs offline with no host mounts, a read-only root, an unprivileged user, dropped capabilities and resource limits.

```bash
citriage verify pytest-basetemp --mode sie --approve --prepare
citriage verify pytest-terminal --mode sie --approve --prepare
citriage verify pytest-collection --mode sie --approve --prepare
# Optional identity guard rejects a different or stale tested revision:
citriage analyze pytest-basetemp \
  --expected-sha c666c83bfdd917d3e1e90753350b707e1bfc0825 --json
```

Without `--approve`, `verify` records a blocked decision and exits 2. `analyze` stops at approval and exits normally. No source patch, shared branch change, PR comment or CI trigger is available. A frontier LLM is not required. Tool calls are a fixed allowlist, never generated shell commands.

Every investigation writes a new version-2 JSON report, checksum sidecar and any test output/JUnit files under `artifacts/agent`. Use `--json` for machine-readable output. An explicit `--output` must stay inside that directory and use a fresh location. Existing reports are not overwritten. Results distinguish `failure_reproduced`, `failure_not_reproduced`, `verification_blocked`, `insufficient_evidence` and `environment_mismatch`. A reproduction verifies symptoms, not a root cause or a fix.

```bash
# Three real verifications, one uncertainty case and six unsafe requests:
make demo-agent PYTHON=.venv/bin/python
# Safety and uncertainty alone do not execute tests:
citriage safety-demo
citriage analyze uncertainty-no-selector
# Full workflow timing/memory comparison, plus six approved verifications:
make benchmark-agent PYTHON=.venv/bin/python
# Opt-in live engine and end-to-end tests; prepare the trusted images first:
CITRIAGE_LIVE_SIE=1 CITRIAGE_AGENT_E2E=1 make test PYTHON=.venv/bin/python
```

Start the [local SIE server](#local-superlinked-sie) before the live demo or benchmark. Docker must be running for verification. A missing service produces a visible deterministic fallback in normal investigations. Live demonstrations and comparisons fail if required inference did not occur. Full benchmark results separate three authentic incidents, three existing controlled cases, the partial upstream incident and the uncertainty fixture.

## Analyze a real CI failure

No manually curated prior history is needed to identify a failing selector **explicitly named by CI**:

```bash
citriage triage --log /path/to/job.log --json
# Or an existing JUnit XML file:
citriage triage --junit /path/to/results.xml --json
```

When dated historical evidence is available, supply it separately:

```bash
citriage triage --log /path/to/job.log \
  --history /path/to/history.json \
  --ci-time '2026-11-30T10:00:00Z' --json
```

The optional `--history-only` mode suppresses current-CI candidate evidence, useful for a fairer retrieval-only baseline. The tool never invents a candidate from keyword similarity alone. A failure named in the current log is cited with its log SHA-256 and line number; historical records are **separately labeled** and must be dated strictly before the supplied CI time. An absent CI time means chronology was **not checked**. A user-provided time does not independently authenticate an upstream job.

Saved history schema:

```json
{
  "records": [
    {
      "id": "CI-PRIOR-0001",
      "test": "tests/test_module.py::test_case",
      "paths": ["package/module.py"],
      "summary": "Failure description with meaningful context",
      "source": "https://github.com/OWNER/REPO/actions/runs/EXAMPLE",
      "timestamp": "2026-11-01T10:00:00Z"
    }
  ]
}
```

Reports include source format/digest, observed CI failures, historical support counts, exception groupings, bounded recommendations and evidence records, uncovered trace paths, SIE telemetry, chronology, verification status, and an action audit. **Structural/source evidence does not establish that a test detects a bug or that a CI failure's root cause was found.** In logs with multiple failures, global tracebacks are *not* attributed to individual failed selectors without proof.

## Opt-in test verification

For a local checkout you explicitly trust and are authorized to execute:

```bash
citriage triage --log /path/to/job.log \
  --repo /path/to/trusted/checkout \
  --execute --approve-trusted-repo \
  --json --audit /tmp/citriage-audit.json
```

The agent will run no more than three validated pytest selectors, using argument arrays rather than a shell, inside a temporary copy. It checks the original checkout's full file fingerprint before/after. Reproduction is reported **only** if a locally failing selector matches an explicitly failed selector in the archived CI report. A different failure is classified as `other_or_unclassified_test_failure`; a passing rerun is `tests_passed`, not "fixed". Unsafe paths, absent selectors, missing approval, missing test files and excessive repository size are blocked. No PR comments, CI triggers, source patches, or shared-branch changes are performed.

**Security limitation:** A disposable copy is *not an OS sandbox*. Pytest test code can execute arbitrary Python, access the network, or modify external resources. Do not grant execution approval for untrusted repositories. The approved checker disables pytest plugin autoload and user site packages, but these are not security boundaries.

## Capture authentic public GitHub Actions evidence

`capture-github` is a read-only acquisition helper, not a run trigger:

```bash
# For public runs this may work without a token. For rate-limited/private runs:
export GITHUB_TOKEN='YOUR_TOKEN_FROM_A_SECURE_VAULT'
citriage capture-github --repo OWNER/REPO --run RUN_ID --job FAILED_JOB_ID \
  --out cases/real/job-1
```

It checks that the selected job belongs to a completed workflow and failed, downloads the original archived log, and writes `job.log`, run/job metadata, `provenance.json`, and a draft `benchmark-case.json` with a verified digest. Tokens are kept off cross-origin archive requests and output files. The workflow run's `head_sha` can differ from the SHA checked out by `actions/checkout`. When an explicit logged Git command prints a full SHA, the importer verifies it against GitHub's commit API and saves the proof. Otherwise the checkout remains unverified. If GitHub has expired or removed the log (HTTP 410), select another run or retrieve an existing official JUnit artifact.

For each authentic case, record environment/dependencies and verify the selected tests in an approved checkout at the tested revision. The recovered ZIP initially contained zero reproduced public cases. Stage 1 acquired accessible pytest logs and reproduced all three accepted incidents. The partially reproduced subprocess case is preserved separately. See [real-evidence procedure](docs/REAL_CASE_EVIDENCE.md) and [accepted evidence](cases/real-ci/README.md).

## Pinned replay benchmark

```bash
make benchmark
# Raw per-case telemetry:
citriage benchmark --manifest samples/benchmark-controlled.json --json
```

The replay requires exact SHA-256 matches for every saved input. It can ingest additional authentic incident manifests following the format in `samples/benchmark-controlled.json`. Path traversal, changed artifacts, invalid selectors, missing exact real checkout SHA, and malformed history are rejected.

**Measurement warning:** The bundled replay is **3 controlled cases**, and the failing selectors are already explicitly named by CI. Top-1/3 hits here measure reproduction-plan eligibility, **not predictive accuracy or SIE lift**. [Measured outcomes](docs/RESULTS.json) and [per-case replay](docs/CONTROLLED_BENCHMARK.json) label them accordingly. No external repository tests are run by the benchmark command.

## Local Superlinked SIE

The SIE integration calls **`SIEClient.score()`** with the CI failure context and supported test/evidence candidates. Returned scores determine ordering within evidence tiers and therefore the approved execution order. Stable candidate IDs retain their source record IDs. Semantic scores cannot admit unsupported tests or override stronger evidence tiers. At most 24 candidates are scored. Singleton plans skip inference.

Only loopback endpoints are accepted. Environment proxy settings, redirects, implicit API credentials and remote SIE execution are disabled for scoring requests. No hosted API key is needed. Public model weights must be downloaded once. These commands were verified on macOS Apple Silicon, CPU mode, Python 3.12.16.

```bash
python -m pip install -e '.[test,sie]'
# Prime the public, pinned model before the first scoring request.
env -u HF_TOKEN -u HF_HUB_TOKEN HF_HOME="$PWD/.hf-cache" \
  HF_HUB_DISABLE_IMPLICIT_TOKEN=1 hf download \
  cross-encoder/ms-marco-MiniLM-L-6-v2 \
  --revision c5ee24cb16019beea0893ab7796b1df96625c6b8 \
  --include '*.json' '*.safetensors' '*.txt' '.gitattributes' 'openvino/*.xml'
env -u SIE_API_KEY -u SUPERLINKED_API_KEY -u HF_TOKEN -u HF_HUB_TOKEN \
  HF_HOME="$PWD/.hf-cache" HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
  OMP_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false \
  SIE_IPC_SOCKET_PATH='.sie.sock' \
  sie-server serve --host 127.0.0.1 --port 18080 --device cpu \
  --models cross-encoder/ms-marco-MiniLM-L-6-v2 --no-tracing
```

The existing environment was installed with uv and has no pip module. In that environment, replace the first line with `UV_CACHE_DIR="$PWD/.uv-cache" uv --no-config pip install --python .venv/bin/python -e '.[test,sie]'`. A fresh standard-library venv from Quick start includes pip.

The relative `.sie.sock` path keeps the socket inside the current project and avoids macOS's Unix-socket pathname limit. A fresh-install audit caught `AF_UNIX path too long` when an unnecessarily deep absolute socket path was used. The corrected startup command was then independently retested.

In a second terminal, activate the same environment, then run the inference-only demonstration. It reads frozen artifacts and does not execute third-party tests.

```bash
make demo-sie PYTHON=.venv/bin/python
citriage triage --log cases/real-ci/pytest-basetemp/job.log \
  --mode sie --sie-url http://127.0.0.1:18080 --json
CITRIAGE_LIVE_SIE=1 make test PYTHON=.venv/bin/python
```

`make compare-sie PYTHON=.venv/bin/python` repeats each ranking 21 times, prepares the pinned Docker images, and explicitly approves six restricted container replays, one per accepted incident per mode. Preparation needs dependency downloads. Test execution has no network access. It saves inputs, responses, timings and reproduction receipts to a new `artifacts/sie-comparison.json`. Existing reports are never overwritten. For another run, use `citriage compare-sie --repeats 21 --prepare --verify --approve-trusted-repos --output artifacts/another-comparison.json`.

Normal triage visibly falls back to the unchanged deterministic plan when dependencies or the service are unavailable, or when responses fail validation. The live comparison instead fails if required scoring did not occur. First model provisioning can exceed the 30-second scoring budget. Prime the cache, allow startup to complete, and rerun. Hosted SIE remains outside this CLI's scope.

Current primary sources are the [Superlinked Cookbook](https://github.com/superlinked/cookbook), its [self-hosting guide](https://github.com/superlinked/cookbook/blob/main/SELF_HOSTING.md), [SDK 0.11.3](https://pypi.org/project/sie-sdk/0.11.3/) and [server 0.11.3](https://pypi.org/project/sie-server/0.11.3/). Their checked versions and document hashes are saved in the [source manifest](evidence/sie/sources.json).

## Evaluation and scope

- [Final audit, fresh-install failure/correction and measured results](docs/FINAL_AUDIT.md)
- [Current organizer requirement audit and submission blockers](docs/ORGANIZER_AUDIT.md)
- [Current agent workflow, verification and memory measurements](docs/AGENT_VERIFICATION.md)
- [Verification and measurements](docs/VERIFICATION.md)
- [Live SIE comparison and reproducible setup](docs/SIE_VERIFICATION.md)
- [Three-minute demonstration](docs/DEMO_SCRIPT.md)
- [Real-world evidence and provenance procedure](docs/REAL_CASE_EVIDENCE.md)
- [Competition submission gate](docs/SUBMISSION_GATE.md)
- [Initial independent sprint decisions](docs/SPRINT_DECISIONS.md)

All work stays in this independent codebase. The frozen ChangeLens practice repository remains untouched. **The dedicated competition entry was submitted and its saved state independently reopened on December 5.** Historical verification snapshots retain their original pre-submission status; the receipt above supersedes those status fields.

CLI modes are `analyze`, `verify`, `demo-agent`, `benchmark-agent`, `safety-demo`, `triage`, `capture-github`, `audit-real`, `compare-sie`, `benchmark` and `demo`. The general `triage --execute` command retains its earlier trusted-copy behavior and does not provide the real-incident container's OS isolation. Use `verify <case-id>` for the fixed isolated workflow described here.

## Source and publication provenance

`cases/real-ci` holds the exact public CI artifacts, source archives, commit/job/run records and pinned manifests. `evidence/sie` and `evidence/agent` preserve the earlier measured stages. `submission/final` contains the final fresh installation, benchmarks, captured demonstration and their provenance ledger. Authentic incidents, controlled faults, partial reproductions and uncertainty fixtures remain separately labeled.

The [four-minute MP4](submission/final/demo/ci-triage-demo.mp4) is a captioned reconstruction from actual captured CLI outputs, not a live screen recording. Its [raw-output view](submission/final/demo/capture.json) records command exits, timings and original stdout hashes. Pauses and local-path redactions are disclosed. The [third-party notice](docs/THIRD_PARTY_NOTICES.md) preserves pytest's license and attribution.

The publication copy removes local paths from derived receipts and records original/published hashes in `PUBLICATION_PROVENANCE.json`. Its checksum lists describe those public views, while immutable upstream inputs retain their original hashes. No credentials, private registration links or private execution directories are included. The private original workspace retains unredacted receipts. `tools/build_release.py` creates a new publication copy inside the competition folder; it does not publish or submit anything.
