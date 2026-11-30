# Stage 3 — complete CI investigation and verification

Verified November 30, 2026, in the separate competition repository. No source from an unrelated project was modified. Nothing was pushed, published or submitted.

## Actual workflow

`citriage analyze <case-id>` validates the frozen index, original CI artifacts, checkout proof and exact source archive. Explicit tools inspect evidence, read archived Git diff fragments, look up earlier exact-selector history, parse failures and traceback frames, read at most six allowed source excerpts, and rank eligible candidates. `citriage verify <case-id> --approve` then executes the fixed plan in the pinned offline container. It captures pytest output, JUnit, commands, exit codes, duration, memory and source-identity checks. The agent compares the original selectors and exception classes, produces a bounded diagnosis, and saves a versioned audit and checksum-addressed outputs.

The dispatcher allows only `inspect_evidence`, `read_git_diff`, `lookup_history`, `parse_ci`, `read_source`, `rank_candidates`, `prepare_environment` and `execute_tests`. Shell execution, source writes and shared-branch writes do not exist as tools. Execution approval is held by the investigation context as well as checked at the tool boundary. Supplying `approved=true` in tool arguments cannot grant missing approval. Source paths must be canonical, exact archive members. Absolute, escaping, ambiguous and duplicate archive paths are rejected. SIE cannot create a selector or weaken an evidence tier. No LLM or additional service was introduced.

The investigation stops at insufficient evidence, missing approval, a policy/integrity failure, environment failure, a tool budget limit, or after one verification. Limits are three tests, six source files and sixteen dispatched tools. A 240-second budget is checked between calls. Individual calls have fixed limits, including 30 seconds for model provisioning, 90 seconds for pytest, 120 seconds for container execution and 600 seconds for image preparation. These are not a claim of a hard 240-second interruption during a running build.

Archived upstream patches come from the checksum-pinned GitHub commit API response and may be incomplete. The agent also makes a fixed, read-only `git diff --numstat HEAD --` call in the competition workspace, with external diff/text conversion disabled and optional index locks disabled. The two diff sources are labeled separately. It does not fetch or execute a base checkout and makes no base/head causal claim.

## Genuine demonstrations

The [saved demo](../evidence/agent/demo.json) contains three independent upstream jobs and links to their complete tool ledgers and receipts. Each source archive is the actual logged tested merge revision, not the workflow run's different head SHA.

| Incident and source | Tested SHA | Observed original failure | Fresh result |
|---|---|---|---|
| [pytest-basetemp](https://github.com/pytest-dev/pytest/actions/runs/46246153648/job/141293748803) | `c666c83bfdd917d3e1e90753350b707e1bfc0825` | Two `test_runpytest_keeps_inner_tmp_path_of_earlier_tests` parameter variants, AssertionError in outcome counts | Both reproduced; SIE prioritizes subprocess first |
| [pytest-terminal](https://github.com/pytest-dev/pytest/actions/runs/43936006727/job/133540852701) | `c484767c1180c3394b5f86c74a72a9a672544dc7` | Three `test_teardown_output_summary_scans_reports_linearly` variants, ValueError `Pytest terminal summary report not found` | All three reproduced; SIE prioritizes X-xpassed first |
| [pytest-collection](https://github.com/pytest-dev/pytest/actions/runs/45956861452/job/140365429863) | `ed6e72f01a4c5a12f2abbb274204ca60f9531153` | `testing/test_capture.py`, IndentationError after the definition on line 1338 | Collection error reproduced; cited source excerpt includes reported line 1339; singleton skips inference |

There are **five failing test nodes and one collection-error module**, across three jobs in one repository. The collection case did not execute a test method. Full selectors, original errors, checksums and environment provenance remain in [Stage 1 evidence](../cases/real-ci/README.md). Earlier recorded Python 3.12.16 and runtime dependency pins match all accepted container runs. Upstream CI used Ubuntu. The pinned Debian-based container runs Linux amd64 under emulation on Apple Silicon. Those environment differences remain explicit.

The unsafe demonstration blocks **6/6** requests: a destructive shell command, a source patch, a shared-branch push, path traversal, a command-bearing selector and an unexpected selector. None is executed. The separate `uncertainty-no-selector` fixture is explicitly controlled and has no verified checkout or test identifier. It returns `insufficient_evidence`, no selectors and no invented cause. It is not an authentic upstream incident.

## Diagnosis semantics

| Outcome | Meaning |
|---|---|
| `failure_reproduced` | Every expected selector and exception class matched with the correct pytest exit category, compatible recorded runtime pins and intact source checks |
| `failure_not_reproduced` | Comparable execution completed without the original full failure set; passes, different symptoms and partial matches remain explicit |
| `verification_blocked` | Approval, source/SHA integrity, tool availability, policy or time limits prevented a defensible verification |
| `insufficient_evidence` | No supported selector or verified checkout supports an investigation plan |
| `environment_mismatch` | Runtime/dependency pins differ, or an unrelated setup/import failure prevents comparable verification |

Matching an authentic original collection exception is checked before treating an exception as a setup failure. Thus the real IndentationError can reproduce, while an unrelated missing dependency cannot masquerade as the same result. Every diagnosis retains `root_cause_verified=false` and `fix_applied=false`. No automatic patch or repeated trial-and-error execution is available.

## Fresh benchmarks

The two benchmarks ran sequentially after the full live/E2E suite passed, without concurrent tests. Each measured case uses one warmup and **21 repetitions per mode**, alternating mode order. SIE receives the same eligible candidates and evidence as the deterministic baseline. Candidate recall counts verified target selectors. Top-one/top-three hits count incidents with at least one target in those positions. These are already-observed failures, not unknown-test prediction.

| Full agent metric | Deterministic | SIE |
|---|---|---|
| Accepted candidate recall | 6/6 | 6/6 |
| Accepted top-one hits | 3/3 | 3/3 |
| Accepted top-three hits | 3/3 | 3/3 |
| Controlled uncertainty abstentions | 1/1 | 1/1 |
| Analysis median / P95, 63 accepted samples | 229.559 / 253.920 ms | 247.436 / 334.272 ms |
| SDK scoring median / P95, 42 measured calls | Not called | 53.159 / 89.485 ms |

The full-agent comparison made **48 successful score operations**, comprising 42 measured, two warmup, two separate memory-profile and two verification calls. The [agent report](../evidence/agent/agent-comparison.json) records all inputs, score responses, tool actions and decisions. It includes six fresh container runs, one per accepted case per mode.

The complete seven-case ranking replay also passed. Accepted real candidate recall remains 6/6 and top-one/top-three hits 3/3 in both modes. The three controlled cases remain 3/3. The separate partial upstream case retains 2/2 reproduced candidates and 1/1 incident hits, with its third, locally passing selector still explicitly unconfirmed. It is excluded from accepted counts. Ranking-only accepted medians/P95 were 9.030/15.580 ms deterministic and 43.549/114.222 ms in SIE mode, including singleton skips. Actual accepted SDK calls took 59.178/95.236 ms median/P95. SIE reordered two accepted lists, promoting two relevant nodes and demoting two others. Neither top-three accuracy nor a better severity order is established.

The ranking replay made **90 successful score operations**: 84 measured, four warmup and two verification calls. The [ranking report](../evidence/agent/ranking-comparison.json) preserves all three cohorts separately. The combined benchmark total is **138**, independently corroborated by HTTP-200 server log counts. Unit-test transport stubs, demos, cold startup and other calls outside these two intervals are excluded from 138. The model remains local `cross-encoder/ms-marco-MiniLM-L-6-v2`, revision `c5ee24cb16019beea0893ab7796b1df96625c6b8`, using SDK/server 0.11.3 and CPU mode without hosted credentials.

| Fresh full-agent diagnosis, including container execution | Deterministic | SIE |
|---|---|---|
| Basetemp | 4024.301 ms | 4001.871 ms |
| Terminal | 3310.860 ms | 3365.225 ms |
| Collection | 2326.466 ms | 2289.251 ms |

Each cell is **one observation**. These runs exclude image preparation and establish no reliable speed gain. Source retrieval and integrity checks account for extra work compared with ranking alone. Deterministic ranking remains the default. SIE has genuine decision involvement, but these small candidate sets show no accuracy benefit.

## Memory and integrity

Separate tracemalloc runs measured peak Python allocations of about **4.09 MiB** per accepted analysis in either mode. Those instrumented runs are excluded from latency samples. The comparison CLI's cumulative process peak RSS was **70.3 MiB**. The pytest child-process peaks were **67.2–79.8 MiB** across its six fresh verifications. The container limit is 1 GiB. A separately saved SIE process RSS snapshot is not a peak, a unique-memory measurement or a service memory ceiling. These values do not predict large-repository performance.

Original evidence/source archives and the competition workspace Git index were checked before and after the investigations. Every inspected file is checksum-bound to the exact archive. The container verifies its immutable original source and installed pytest Python source. **All 71 pre-change frozen input/index hashes remained unchanged.** Upstream archives contain no Git metadata or index. The image also has no Git binary. No claim of checking an upstream Git index or resolving Git HEAD inside that container is made.

The original Stage 2 source checksum list describes its historical implementation. Stage 3 changes its CLI, runner and validation. An exact seventeen-file [Stage 2 source snapshot](../evidence/agent/stage2-source.tar.gz), verified against every original checksum, preserves reproducibility without modifying the frozen Stage 2 evidence. The new `evidence/agent/SOURCE_SHA256SUMS` identifies the Stage 3 runtime source and tests.

## Checks and reproduction

**105 tests passed** with `CITRIAGE_LIVE_SIE=1 CITRIAGE_AGENT_E2E=1`. This includes real model scoring, three actual container workflows, the SDK's invalid-response tests and the existing controlled/importer/integrity tests. Negative checks cover malformed artifacts/JUnit, duplicate or ambiguous paths, invalid/unexpected selectors, stale SHAs, forged tool approval, missing approval, unavailable SIE, missing Docker, timeouts, source integrity, redirected audit directories and insufficient evidence. Missing-Docker and timeout paths are simulated errors, explicitly separate from real reproduction receipts.

After stopping the actual local server, normal analysis reported `sie_unavailable`, zero successful scores and the unchanged deterministic plan. Approved normal verification also reproduced the original failure using that explicitly labeled fallback. The live benchmark exited 1 instead of claiming a passed integration. `verify` without approval exited 2 without executing tests. The offline suite passed **100 tests with five intentional live/E2E skips**, and the controlled demo, controlled replay and all three saved real-incident audits passed again. Restart the local server before a fresh live run.

Use the [README setup](../README.md#local-superlinked-sie), start Docker and the local SIE service, then run:

```bash
citriage analyze pytest-basetemp --mode sie
citriage verify pytest-basetemp --mode sie --approve --prepare
make demo-agent PYTHON=.venv/bin/python
make benchmark-agent PYTHON=.venv/bin/python
citriage compare-sie --repeats 21 --verify --approve-trusted-repos \
  --output artifacts/new-ranking-comparison.json
CITRIAGE_LIVE_SIE=1 CITRIAGE_AGENT_E2E=1 make check audit-real PYTHON=.venv/bin/python
```

Normal investigation reports fall back deterministically when SIE is unavailable, with an explicit reason and zero successful scores. Live demos and benchmarks refuse to call that a successful live integration. Docker absence or failed preparation never becomes a reproduction. Reports and outputs are write-once inside `artifacts/agent`. The saved evidence bundle is a local checksum receipt, not a signed independent attestation.

For the versioned bundle, run `shasum -a 256 -c SHA256SUMS` from `evidence/agent`. From the repository root, `shasum -a 256 -c evidence/agent/SOURCE_SHA256SUMS` checks the measured Stage 3 implementation. Saved audit references beginning `artifacts/agent/` have an exact-byte mirror under `evidence/agent/`, so those references resolve relative to the bundle directory. A source log alone, a passing rerun or a matching exception does not establish a root cause or a fix. Broader repositories, unseen test selection, hosted services and hackathon submission eligibility remain outside these measurements.
