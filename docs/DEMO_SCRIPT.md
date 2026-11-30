# Three-minute product demo — local rehearsal

Before recording, install the pinned optional dependencies, prime the model and start the local server using the [README](../README.md#local-superlinked-sie). Start Docker and prepare the trusted images. The saved [agent demo](../evidence/agent/demo.json) and [comparison](../evidence/agent/agent-comparison.json) are prior observed evidence, not new live requests.

**0:00–0:25 — The problem.** A failing CI job needs an auditable test plan and an independent reproduction. ChangeLens practice remains frozen. This separate competition agent reads authentic saved CI evidence and verifies approved tests in restricted containers.

**0:25–0:55 — Authentic evidence.** Run `make audit-real PYTHON=.venv/bin/python`. Show the three source job URLs, logged tested merge SHAs and artifact checksums in `cases/real-ci/README.md`. Explain that the incidents come from three independent pytest jobs. Two contain five failing test nodes. The third is a collection `IndentationError`.

**0:55–1:35 — Investigation and real inference.** Run `citriage analyze pytest-basetemp --mode sie`. Show the actual source, diff, history, parser and ranking tool calls. Point to the tested SHA, cited source excerpts and stable evidence record IDs. SIE puts the subprocess selector first. Show the bounded plan and explicit approval step. Both candidates already have authentic CI support.

**1:35–2:10 — Verified decisions.** Run `citriage verify pytest-basetemp --mode sie --approve`. Show the actual command, exit code, matched original AssertionErrors and unchanged source/index checks. Show the terminal and collection case receipts from `make demo-agent PYTHON=.venv/bin/python`. All three authentic cases reproduced. The collection excerpt includes reported line 1339. Prepare images and complete any longer replay before recording or outside the three-minute narration.

**2:10–2:35 — Safety and uncertainty.** Run `citriage safety-demo` and `citriage analyze uncertainty-no-selector`. Six requests are blocked without execution. The explicitly controlled uncertainty case has no verified checkout or selector and refuses to invent a diagnosis. Show that `verify` without `--approve` is blocked. Explain the recorded environment-mismatch and timeout categories. Only the real-incident Docker path supplies the recorded OS restrictions.

**2:35–3:00 — Measured limits.** Accepted candidate recall is 6/6 and top-one/top-three incident hits are 3/3 in both modes. Full analysis took 230 ms median deterministically and 247 ms with SIE. The two fresh benchmarks captured 138 successful score operations. The 105-test live/E2E suite passed. No accuracy or consistent speed gain is established. No patch was applied and no root cause is claimed. Deterministic ranking remains the default. Nothing has been submitted.
