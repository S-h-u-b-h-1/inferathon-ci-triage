# CI Failure Triage Agent

Track: Agentic Engineering

Developers investigating failed CI need more than a log summary. This agent validates an authentic job's tested commit and evidence, inspects relevant source and commit diff fragments, prioritizes supported tests using local Superlinked SIE, requests approval, runs a fixed test plan in an offline restricted container, and reports whether the original failure reproduced.

The prototype uses deterministic eligibility and evidence tiers to prevent semantic similarity from inventing source relationships. SIE scores change ordering among supported candidates and therefore the approved execution order. Stable record IDs preserve citations throughout. No frontier LLM, arbitrary generated shell command, source patch, CI trigger or shared-branch write is involved.

Three independent public pytest incidents reproduced: two basetemp AssertionError variants, three terminal-summary ValueError variants, and one collection IndentationError. The collection failure is a module error, not an executed test function. Each receipt records original source/job links, tested SHA, exact commands, exit code, output, duration, environment and source integrity.

The comparison retains separate authentic, controlled, partially reproduced and uncertainty cohorts. Candidate recall and top-three hits are unchanged between deterministic and SIE ranking on the accepted cases. SIE is meaningfully involved, but no general accuracy or reliable speed improvement is claimed. The demonstrations include six blocked unsafe requests and a clearly labeled controlled uncertainty case.

Current limitations include one upstream project, small sets of already-named failures, a fixed incident allowlist, no root-cause proof or automatic repair, and recorded differences between Ubuntu CI and the pinned Debian-based reproduction container. Final installation, test and benchmark receipts accompany this package.

Submission status: prepared locally. The organizer's current brief gives December 7, 2026, but the exact cutoff hour, portal and final upload instructions remain unverified. No official submission or receipt is claimed.
