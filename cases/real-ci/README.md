# Authentic CI incidents

Collected and independently replayed November 30, 2026. All three accepted incidents come from distinct pytest pull requests, workflow runs, tested merge commits, and code changes. The source is the public pytest repository. Each directory contains the original job log, captured GitHub run/job/commit metadata, source archive, exact CI dependency pins, provenance, and a checksum manifest. [Public repository](https://github.com/pytest-dev/pytest)

| Accepted incident | Workflow run and failed job | Actual tested checkout SHA | Reproduced result |
|---|---|---|---|
| `pytest-basetemp` | [Run 46246153648, job 141293748803](https://github.com/pytest-dev/pytest/actions/runs/46246153648/job/141293748803) | `c666c83bfdd917d3e1e90753350b707e1bfc0825` | Both `testing/test_pytester.py::test_runpytest_keeps_inner_tmp_path_of_earlier_tests[inprocess]` and `[subprocess]` failed with the original `AssertionError` comparing one passed test with three expected. |
| `pytest-terminal` | [Run 43936006727, job 133540852701](https://github.com/pytest-dev/pytest/actions/runs/43936006727/job/133540852701) | `c484767c1180c3394b5f86c74a72a9a672544dc7` | All three `testing/test_terminal.py::test_teardown_output_summary_scans_reports_linearly` variants failed with `ValueError: Pytest terminal summary report not found.` |
| `pytest-collection` | [Run 45956861452, job 140365429863](https://github.com/pytest-dev/pytest/actions/runs/45956861452/job/140365429863) | `ed6e72f01a4c5a12f2abbb274204ca60f9531153` | Collection of `testing/test_capture.py` failed with `IndentationError: expected an indented block after function definition on line 1338`. No test method was executed in this case. |

The workflow's run-head SHA differs from the tested merge SHA in each case. The importer requires a full SHA printed after the checkout action's explicit `git log -1 --format=%H` command and matching GitHub commit metadata. The printed SHA must fall within the successful checkout step's API timestamps, allowing for the API's one-second precision. The manifests retain the command and SHA line numbers. Every observed selector and error is read from the job's final pytest summary or its matching collection-error block. Nested pytester sessions remain in the original archive and contribute zero additional incidents.

## Audit all three

From the project root, with the package installed in its Python environment, run this command.

```sh
make audit-real PYTHON=.venv/bin/python
```

This verifies the pinned collection index, every artifact and manifest checksum, run/job relationships, actual checkout proof, dependency provenance, original failure labels, saved output digests, source identities, and every reproduced selector and exception. It also reruns deterministic triage on the original logs. Saved execution results are explicitly labeled. The command needs no Docker service, network, or credentials.

The accepted index SHA-256 is `92f18a9972932b6d59d3a82a90216c094dc50927ac191576f220cbfb89a91461`. The application pins that digest. A checksum provided by a new manifest alone cannot establish checkout identity. [Accepted index](index-accepted.json) · [Observed reproduction report](verified-reproduction/report.json)

## Fresh reproduction

Start Docker Desktop or another compatible Docker engine. The recipe uses Linux amd64, Python 3.12.16, and the official Python base image pinned by digest. The preparation step downloads the exact dependency versions printed in the CI job and builds the archived source in a disposable image. Model or GitHub credentials are unnecessary.

```sh
make reproduce-real PYTHON=.venv/bin/python
```

This command approves the three fixed, inspected recipes, prepares their images, and executes them with networking disabled. It creates a new `artifacts/real-ci-rerun` directory and refuses to overwrite it. For a later run choose a new result directory.

```sh
.venv/bin/citriage audit-real --prepare --reproduce --approve-trusted-repos \
  --output artifacts/real-ci-another-run
```

The test command is fixed to `python -m coverage run -m pytest --color=no --junitxml=/tmp/results.xml -- <archived selectors>`. Each container runs as an unprivileged user with a read-only root, no host mounts, no network, no Linux capabilities, and no privilege escalation. Limits are one CPU, 1 GiB memory, 128 processes, a 256 MiB temporary filesystem, a 90-second pytest timeout, and a 120-second outer timeout with container cleanup. Test commands use argument arrays. The recipes receive no caller credentials.

Before testing, the runner compares every original source file against a manifest computed from the archived checkout. It also checks that installed pytest Python modules match those source bytes. Source and evidence fingerprints are checked again after the run. Generated build metadata is recorded separately through package versions.

## Execution scope and limits

The accepted replay matched **three incidents**, including **five executed failing pytest nodes** and **one collection module**. The two test runs exited 1. The collection run exited 2 with the same module and exception. Each case has local stdout and JUnit XML in `verified-reproduction/`. These are freshly observed outputs from the archived source. The XML files are local replay artifacts.

All three replay environments matched the captured Python 3.12.16 version and every recorded runtime dependency version. Upstream used GitHub's Ubuntu runner. Replay used a Debian-based official Python container under amd64 emulation on Apple Silicon. The runner image, kernel, filesystem, hostname and test scope differ. We reproduced the listed failures with those differences. This audit makes no base/head comparison, causal accuracy claim, fix claim, or claim to have rerun the whole CI matrix. Dependency downloads need public package-registry access during image preparation. Existing local images permit offline test execution.

The preliminary collection in `index.json` and `reproduction/` also preserves `pytest-popen`. Its two `ValueError: flush of closed file` failures reproduced, while `test_pytester_outcomes_with_multiple_errors` passed. The archived traceback for that assertion contains delayed subprocess resource warnings. The recorded result remains **partial**, and it contributes zero incidents to the accepted denominator. The intermediate `accepted-reproduction/` report predates the final source-manifest identity checks. The `verified-reproduction/` report is the final evidence.

The logs already name the failure selectors. Recommendation hits measure selection of an observed failure for replay. They provide no estimate of unseen failure prediction or Superlinked ranking improvements.
