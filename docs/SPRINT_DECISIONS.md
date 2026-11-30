# Independent sprint decisions (2026-11-30)

- **Project:** CI Triage Agent (fresh separate codebase). No copy from frozen ChangeLens practice source.
- **Scope:** Diagnose saved pytest CI failure, cite dated evidence, use SIE score to prioritize eligible tests, require human approval, run selected pytest tests inside a disposable copy, and report observed outcome with immutable event trail.
- **Eligibility:** The official Agentic Engineering track permits participant-defined workflows but requires authentic engineering work, tools, verified outcomes, three real cases, one measured number, and a safety/uncertainty demonstration.
- **Security:** Never execute a shell command from CI logs or model output. No PR comments, code edits, CI dispatch, or shared-branch actions. Source execution requires explicit approval; temp copy is NOT OS network/privilege sandbox.
- **Submission blockers:** Three independently sourced actual CI failures, exact-SHA replay verification, measured SIE benefits or honest null result, portal URL, deadline hour, current pre-existing-code reuse policy.
- **Anti-overclaim:** Controlled synthetic failures validate execution flow only. Genuine public CI incidents and regression accuracy remain unverified.
- **Next step:** Select one accessible public Python repository with downloadable JUnit XML / Actions logs and reproducible pinned CI failures. Build a 3-case real evidence pack before submission.
