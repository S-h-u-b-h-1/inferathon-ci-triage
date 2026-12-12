# TraceTriage website

The public website runs fresh incident analysis using the existing `citriage.core.build_report` engine. The real upstream logs, original test selectors, history and source hashes are preserved in a generated evidence bundle. Log explorer accepts bounded pytest logs and JUnit XML and extracts failures privately in the browser, without waiting for a server request.

SIE score responses, full tool ledgers and Docker verification receipts are recorded evidence from 5 December 2026. The benchmark view reads the published 30 November JSON measurements directly. The website does not start SIE, run Docker, execute user code, write source or push a branch. Public policy evaluation runs without any command-execution capability.

## Run locally

```sh
python3 tools/build_web_demo.py
python3 tools/serve_web.py
```

Open `http://127.0.0.1:8765`. This serves both the static files and the same Python HTTP handler used on Vercel. No frontend install or third-party runtime dependency is required.

The Python API also accepts custom logs for programmatic clients, with format and Unicode validation. The website's Log explorer uses browser extraction by default and sends no custom log contents over the network. Both parsers count only direct JUnit failure/error outcomes, preserving class names and exception types; failure-looking markup inside captured output is ignored. Incident investigations use fresh Python analysis with a separately labeled saved-result fallback. Editing a custom input invalidates the previous result. Custom logs are not persisted by the application or sent to a model provider.

## Presentation

Click **Present** or press **P**. Six guided steps cover the original failure, evidence, recorded verification, SIE ranking, safety and benchmark results. Use Back/Next or the arrow keys outside focused controls. Press Escape to leave presentation mode.

Start with the temporary-directory regression. Investigate the incident, expand the candidate evidence, inspect source or the recorded tool ledger, and open its recorded verification. The SIE comparison shows the subprocess variant moving ahead of the inprocess variant. The safety lab evaluates all six forbidden requests; the uncertainty example selects no tests. Export JSON or Markdown from the investigation, and pytest output/JUnit from its verification receipt.

## Validate and deploy

```sh
python3 -m pytest tests/test_web_api.py
node --test tests/web-parser.test.mjs
```

`web/data/demo.json` is generated from the existing public evidence. Regenerate it after intentional evidence changes. The generator checks original log hashes and the supported-selector set against the preserved reports.

`vercel.json` serves `web/` and exposes `api/triage.py`. Deployment needs the static folder, the API handler, `src/citriage/core.py`, `src/citriage/__init__.py`, and the Python/runtime configuration files. `.vercelignore` restricts CLI releases to these entrypoints. Do not upload source archives, models, environments or local credentials. There are no external fonts, scripts or runtime model services.
