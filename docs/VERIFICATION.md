# Current verification — November 30, 2026

Stage 3 verified the complete inspect, plan, approve, execute, diagnose and audit workflow. **105 tests passed** with real local SIE and container end-to-end checks enabled. Both fresh benchmarks passed, accounting for **138 successful score operations** and twelve container replays across the two comparisons. All three accepted incidents reproduced in each mode. Six unsafe actions were blocked, an uncertainty fixture abstained, and all 71 frozen evidence/index hashes stayed unchanged. [Current results, workflow semantics, memory and limitations](AGENT_VERIFICATION.md)

## Stage 2 checkpoint

Stage 2 independently installed and ran local Superlinked SDK/server **0.11.3**, using a public CPU cross-encoder without hosted credentials. **70 tests passed**, including actual inference and connection-refusal checks. The frozen comparison contains **90 successful scoring operations**, identical supported candidates across modes, and six fresh restricted-container reproductions. All three accepted incidents reproduced in deterministic and SIE-selected order. Candidate recall stayed **6/6**, top-one and top-three incident hits stayed **3/3**, and no general accuracy or speed improvement is established. [Full Stage 2 results, commands and limitations](SIE_VERIFICATION.md)

The evidence bundle includes raw score inputs, candidate-to-record links, decoded responses, HTTP response status and request digests, model revision and weights hashes, tests, and independent execution receipts. [Saved scoring evidence](../evidence/sie/comparison.json)

## Stage 1 baseline

The supplied ZIP was recovered into the separate macOS sprint directory. It contained no Git history. Its SHA-256 is `36e3ec74dc3e9b92b79d630383e63ac1804ac3d9efc5ecd109437a687d110e57`. A local baseline commit `add2510` records the imported source. The baseline passed **32 tests** on Python 3.12.16, its controlled benchmark selected the known failures in **3/3** cases, and all three owned demo failures reproduced.

The implementation now passes **50 focused tests**. Added checks cover nested pytest output, parameter IDs with spaces, scoped collection errors, JUnit exception types, checkout proof within the actual API step timestamps, checksum and identity tampering, archive symlinks, approval boundaries, partial reproduction, and source integrity. [Incident evidence and procedure](../cases/real-ci/README.md)

| Stage 1 check | Verified outcome |
|---|---|
| Real CI artifact importer | Original Actions logs, pytest summaries, and JUnit XML parse with cited identifiers and errors |
| Accepted original incidents | 3 distinct workflow runs, job IDs and tested merge SHAs in the public pytest repository |
| Fresh approved container replays | 3/3 incidents, including 5 failing test nodes and 1 collection-error module |
| Original selector and exception match | All 6 accepted failure identifiers matched, with the correct exit category |
| Python and recorded runtime dependencies | Python 3.12.16 and all recorded version pins matched in every accepted replay |
| Input and code integrity | Original artifact checksums, archived source manifests and installed Python source identities verified |
| Saved result audit | All three original manifests, logs, source identities, local stdout and JUnit artifacts revalidated |
| Preliminary subprocess incident | Partial, 2/3 failure selectors reproduced. Excluded from the accepted count |
| Actual SIE calls at the end of Stage 1 | 0. Subsequently verified in Stage 2 above |

Commands for current verification

```bash
make check PYTHON=.venv/bin/python
make audit-real PYTHON=.venv/bin/python
make reproduce-real PYTHON=.venv/bin/python
git diff --check
```

The upstream GitHub jobs used Ubuntu runners. Independent execution used the pinned Debian-based Python container with Linux amd64 emulation on Apple Silicon. This establishes the listed reproductions under recorded environment differences. It provides no base/head comparison, fix, or general accuracy result. The [original ZIP report](#original-container-verification) below records its earlier environment and limitations.

## Original container verification

This historical report covers the **original imported ZIP**, before the Stage 1 and Stage 2 work above. It does not represent the current verification status or a submission. All tests and demo executions below were run on controlled owned fixtures or saved artifacts.

| Check | Observed result | Qualification |
|---|---:|---|
| Focused automated tests | 32/32 passed | Local container, Python 3.13.5 |
| Controlled independent pytest faults | 3/3 failed, then reproduced | Not real external CI incidents |
| Safety gate | Unsafe `../../etc/passwd` rejected | One controlled check plus unit tests |
| Current-CI standalone candidate | Parsed and cited by SHA-256 and line | Re-runs named failure; not predictive |
| JUnit XML failing test parsing | Unit-tested | No external JUnit artifacts used |
| GitHub collector | Mock API tests passing | Live download **not** verified; archived Flask log returned HTTP 410 |
| Pinned controlled benchmark | 3/3 top-1 and top-3 | Selectors already explicit in CI, **not prediction accuracy** |
| Read-only source check | Checkout tree digest unchanged | For approved owned-case verification |
| Source install | Built/installed local wheel using offline `pip --prefix` | Tested outside project cwd; internet-enabled fresh venv not verified |
| Actual SIE SDK/score in this environment | 0 | SDK/server unavailable; fake-client unit test only |
| Three authentic, exact-commit public CI reproductions | 0/3 | **Submission blocker** |
| Official portal submission | Not performed | Submission format/cutoff hour still to verify |

The 51-repeat saved-evidence replay measured median/P95 in `docs/RESULTS.json`. It includes local file loading and parsing. It does not include model inference or pytest execution. The controlled three-case demo transcript is `docs/CONTROLLED_DEMO.txt`.

## Exact commands run

```bash
PYTHONPATH=src python -m pytest -q tests
PYTHONPATH=src python -m citriage.cli demo --mode fixture
PYTHONPATH=src python -m citriage.cli benchmark --manifest samples/benchmark-controlled.json --json
python -m pip install --no-index --no-build-isolation --prefix /tmp/citriage-installed .
(cd /tmp && PYTHONPATH=/tmp/citriage-installed/lib/python3.13/site-packages /tmp/citriage-installed/bin/citriage --help)
```

No production/source repository, other user project, GitHub branch, or CI job was mutated. Only this isolated project and disposable owned test copies were modified.
