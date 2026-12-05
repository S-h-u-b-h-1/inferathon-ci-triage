# Final technical audit — November 30, 2026

**December 5 status update: SUBMITTED AND REOPEN-VERIFIED.** The dedicated repository is public, has an MIT license and includes Superlinked's required republication permission. Team **tracetriage** submitted the solo Agentic Engineering entry through Geek Space at **11:16 AM IST**, before the confirmed **December 7, 2026, 11:59 PM IST (18:29 UTC)** deadline. The saved repository and demo URLs were verified after reopening the entry. The published video was independently decoded and SIE scoring is visible at 01:02–01:24. [Receipt record](../submission/receipt-2026-12-05.json) · [Fresh compliance verification](SIE_COMPLIANCE.md) · [Organizer requirements and evidence matrix](ORGANIZER_AUDIT.md)

The installation and benchmark results below are the preserved **November 30 evaluation**, not a newly measured December 5 comparison. The internal readiness target is December 6.

## Final verified functionality

The agent validates authentic CI provenance and the actual tested checkout SHA, parses failures and traceback context, reads allowed source files and recorded Git diff evidence, looks up eligible history, uses genuine local SIE scores to order supported candidates, produces a bounded plan, enforces execution approval, runs only allowlisted selectors in a restricted offline container, compares original symptoms with independent observations, and saves a versioned diagnosis and checksum-addressed outputs. No patch or shared-branch action is available.

All three accepted pytest incidents reproduced in each benchmark mode. They comprise **five failing test nodes and one collection-error module**, across three independent jobs in one upstream repository. The agent comparison contains six fresh container runs; the complete ranking comparison contains another six. Full tested SHAs, selectors, original exceptions, job URLs, source digests and observations remain in [accepted incident evidence](../cases/real-ci/README.md) and the [final report](../submission/final/agent-comparison.json).

## Fresh installation and checks

A new project-specific Python **3.12.16** environment installed the declared test and SIE extras. SDK and server versions are **0.11.3**. All **205 installed packages** passed the dependency compatibility check. The actual self-hosted CPU server used public model revision `c5ee24cb16019beea0893ab7796b1df96625c6b8`, without hosted API credentials.

The first fresh server attempt failed with **`AF_UNIX path too long`** because an unnecessarily deep absolute socket pathname was used. That run had **3 failed live checks and 106 passing tests**. Original failure output and server traceback are retained. The startup command was corrected to the short, project-local relative socket `.sie.sock`. The independently installed server then ran successfully, and the complete fresh suite passed **109/109 tests**. [Successful fresh suite](../submission/final/tests-fresh-fixed.txt) · [Preserved failed attempt](../submission/final/tests-fresh-live.txt) · [Startup error](../submission/final/server-fresh.log)

The suite includes real SIE scoring, all three actual restricted-container workflows, malformed-artifact and source/SHA integrity checks, invalid SDK-response handling, timeouts and missing-tool simulations, local endpoint restrictions, approval boundaries, forged approvals, source path ambiguity, traversal, symlinked publication destinations, credential-shaped publication content and uncertainty. Actual network service-down behavior and deterministic fallback were independently verified in the earlier stages. Transport stubs and simulated failures are not counted as actual inference or upstream incidents.

## Final measured comparison

Both final benchmarks ran sequentially in the fresh environment after its full live suite passed. Each case uses one warmup and 21 measured repetitions per mode, alternating mode order. Memory profiling is separate from measured latency. Both modes receive identical frozen CI evidence and candidate eligibility.

| Accepted full-agent measure | Deterministic | SIE |
|---|---|---|
| Candidate recall | 6/6 | 6/6 |
| Top-one incident hits | 3/3 | 3/3 |
| Top-three incident hits | 3/3 | 3/3 |
| Analysis median / P95, 63 samples per mode | 267.784 / 323.499 ms | 330.034 / 433.253 ms |
| Actual SDK score median / P95, 42 measured samples | Not called | 65.885 / 110.345 ms |
| Controlled uncertainty abstentions | 1/1 | 1/1 |

The agent comparison made **48 successful score operations**: 42 measured, two warmup, two memory-profile and two verification calls. The seven-case ranking replay made **90**: 84 measured, four warmup and two verification calls. The combined **138 successful requests** are corroborated by saved HTTP-200 server log intervals. Other tests and demo calls are excluded. [Agent comparison](../submission/final/agent-comparison.json) · [Full ranking replay](../submission/final/ranking-comparison.json) · [Server success lines](../submission/final/server-score-successes.log)

The separate ranking replay retains accepted authentic, existing controlled and partially reproduced upstream cohorts. The controlled three-case hits remain 3/3; the exploratory partial case retains two reproduced targets and its unconfirmed third selector. It is not promoted into the accepted count. SIE changes two accepted orders, with two relevant promotions and two demotions, but produces no measured top-three accuracy lift. These are already-named CI failures, not unknown-test prediction. Deterministic ranking remains the default.

| Single fresh full-agent verification observation | Deterministic | SIE |
|---|---|---|
| Basetemp | 5712.710 ms | 5957.708 ms |
| Terminal | 3987.743 ms | 4246.844 ms |
| Collection | 2465.612 ms | 2472.839 ms |

Each cell is one run, excluding image preparation. No reliable speed improvement is established. Fresh-environment CLI cumulative peak RSS was **71.0 MiB**. Separate accepted-analysis Python allocation peaks were about **4.09 MiB**. Test-process memory and fixed container limits are recorded per receipt. These are local observations, not capacity guarantees.

## Demonstration and safety proof

The [four-minute captioned MP4](../submission/final/demo/ci-triage-demo.mp4) is exactly **240 seconds**, encoded at 1920×1080. It is explicitly labeled a **reconstructed terminal replay from genuine captured command outputs**, not a live screen recording. Pauses are added for readability and local paths are redacted. It shows the real archived CI input, evidence tools, actual SIE response, approval denial, approved execution, all three independent verification outcomes, six unsafe request denials, a clearly controlled uncertainty case and the measured comparison. No mocked successful result is presented as live.

The [capture](../submission/final/demo/capture.json) contains actual command arguments, exit codes, elapsed times, stdout digests and investigation reports. The [redaction ledger](../submission/final/REDACTION_PROVENANCE.json) maps the retained private originals to the de-identified views. The demo is silent and captioned. An undiscovered portal's video-hosting or narration requirements are not claimed satisfied.

## Publication privacy and source provenance

The dedicated publication copy is built from an explicit allowlist. Private incident captures, environments, caches, original private execution folders and registration emails are excluded. Local personal paths are removed from derived views, with original and published SHA-256 values recorded. Original public upstream CI/source artifacts retain their exact bytes and pinned manifest identities. Checksum sidecars and bundle checksum lists are reissued for redacted views. The publication scanner checks credential-shaped content, personal absolute paths and archive members. The original unredacted evidence remains unchanged in the competition workspace.

Frozen practice code is not included. The supplied competition archive and its baseline commit are documented in [the organizer audit](ORGANIZER_AUDIT.md). The source comparison is evidence of file separation, not an organizer ruling on eligibility or conceptual originality. Bundled pytest source retains its upstream license. No legal permission or official rule absent from organizer sources is invented.

## Submission state

The public package contains code, installation instructions, one-command demonstrations, original incident provenance, de-identified audit views, successful and failed setup receipts, comparisons, safety proof, a four-minute MP4 and a project-description draft. The official [Geek Space entry](https://spaces.geekroom.co.in/hackathons/infer-a-thon-superlinked/submit) was submitted and reopened to verify persistence. The portal showed "Response submitted. Thanks for taking part." and the saved timestamp **05 Dec 2026, 11:16 AM IST**. No separate numeric submission ID was exposed. The public receipt omits contact details; the account page requires sign-in. The optional PPT field was left empty. Receipt does not imply shortlisting or judging approval.
