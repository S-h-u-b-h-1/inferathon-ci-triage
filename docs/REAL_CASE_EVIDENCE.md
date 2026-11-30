# Obtaining three **authentic** CI cases

Stage 1 captured and independently reproduced three accepted pytest incidents on November 30, 2026. Their original logs, exact tested SHAs, dependency versions, source archives, stdout and local JUnit results are in [the real-CI evidence directory](../cases/real-ci/README.md). Run `make audit-real PYTHON=.venv/bin/python` to check them. The procedure below remains the acquisition standard. The final container recipes enforce source identity, approval, network isolation and resource limits.

The official track requires real engineering work end to end. The controlled examples are useful tests but cannot replace independently sourced CI incidents. Select a substantial authorized codebase or real PR/CI history, preferably one repository with repeatable pytest failures.

## Per-case acceptance procedure

1. Identify a failed GitHub Actions run with a **job that actually failed during pytest**, not solely installation, linting or an unavailable runner. Record public repository, PR/commit, run ID, job ID, workflow name, platform, dates, and the job's logs or JUnit artifacts.
2. Use `citriage capture-github --repo OWNER/REPO --run ID --job ID --out cases/real/CASE` to save job metadata and the exact log. A token is optional for accessible public artifacts. The command uses read-only GETs, follows only HTTPS redirects, and strips credentials on cross-origin redirects. If GitHub returns HTTP 410, do not invent a log.
3. **Prove the checkout revision independently.** `run.head_sha` is not enough for pull request triggers; inspect checkout steps and any printed `git rev-parse HEAD` or other trustworthy full-commit evidence. Check whether it tested a PR merge reference. Fill the generated `benchmark-case.json`'s `checkout_sha` only after establishing this.
4. Freeze the log hash, source provenance, environment, dependency lock and expected explicit selectors. Preserve all evidence and labels before changing ranking logic. The job timestamp must be later than any historical record used by the agent.
5. In a **trusted** disposable checkout pinned to the tested SHA, reproduce only approved test selectors; preserve pytest output and result JSON. Same selector must fail locally to count as reproduced. A different exception or passing result is uncertainty, not a match.
6. Compare deterministic and **actual local SIE** ordering on the same candidate set. Report distinct cases, calls, top-1/top-3, abstentions, median/P95 time, and whether SIE improves or worsens outcomes. If an observed selector appears verbatim in CI, do not describe recommending it as unseen-regression prediction.
7. Select three genuinely distinct incidents, capture an end-to-end demonstration and show one blocked unsafe action or an explicit uncertainty case. Include the original log checksum and actual verification evidence for each.

## What the capture helper does *not* prove

- A failed workflow job means neither that tests failed nor that its output is retrievable.
- Run-head SHA does not establish checkout SHA for every workflow.
- CI failing selectors reveal already known failures. Rerunning them tests reproducibility, not predictive test discovery.
- A matching exception class without matching selector is not independently verified reproduction.
- A local green pytest run does not establish that the upstream failure was fixed.
- The helper does not install project dependencies or execute any third-party tests.

## Earlier ZIP environment limitation

The original ZIP report described a Flask job whose log download returned HTTP 410. That response supplies no failure selectors or tested checkout proof. In this macOS session, recent pytest jobs provided accessible original logs and complete checkout evidence. The archived failed Flask attempt contributes zero accepted cases. Live SIE remains a separate verification task.
