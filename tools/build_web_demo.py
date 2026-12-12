"""Build a browser-readable view of the published, checksum-bound evidence."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from citriage.core import build_report, read_history


def load(path: str):
    return json.loads((ROOT / path).read_text())


def build() -> dict:
    cases = []
    titles = {
        "pytest-basetemp": ("Temporary directory regression", "Two pytester variants fail the expected outcome counts.", "AssertionError"),
        "pytest-terminal": ("Terminal summary parsing", "Three output variants cannot find the pytest terminal summary.", "ValueError"),
        "pytest-collection": ("Collection stops before tests", "An indentation error prevents the capture module from loading.", "IndentationError"),
    }
    for case_id, (title, description, error) in titles.items():
        report_path = f"submission/compliance-2026-12-05/{case_id}/report.json"
        saved = load(report_path)
        log = (ROOT / f"cases/real-ci/{case_id}/job.log").read_text()
        assert hashlib.sha256(log.encode()).hexdigest() == saved["source"]["sha256"], case_id
        baseline = build_report(log, [], ci_time=saved["triage"]["chronology"]["ci_time"])
        assert set(baseline["candidate_tests"]) == set(saved["triage"]["candidate_tests"]), case_id
        execution = saved["execution"]
        cases.append({
            "id": case_id, "title": title, "description": description, "error": error,
            "kind": "upstream", "repository": "pytest-dev/pytest", "log": log,
            "source": saved["source"], "history": [], "baseline": baseline,
            "recorded_triage": saved["triage"], "code": saved["context"]["code"],
            "diff": saved["context"]["git_diff"], "history_note": saved["context"]["history"]["limitation"],
            "tools": [{k: call.get(k) for k in ("id", "tool", "status", "duration_ms", "result_sha256")}
                      for call in saved["tool_calls"]],
            "verification": {k: execution.get(k) for k in (
                "status", "duration_s", "exit_code", "failure_kind", "matched_failures", "observed_failures",
                "source_sha256_before", "source_sha256_after", "source_manifest_changes",
                "installed_source_mismatches", "stdout", "junit_xml", "command", "limitation")},
            "diagnosis": saved["diagnosis"], "integrity": saved["integrity"], "plan": saved["plan"],
            "report_path": report_path,
        })
    history_path = ROOT / "samples/history/controlled.json"
    history = load("samples/history/controlled.json")["records"]
    for name, title in [("shipping", "Shipping boundary"), ("surcharge", "Surcharge calculation"), ("pickup", "Pickup notification")]:
        log = (ROOT / f"samples/logs/owned-controlled-{name}.txt").read_text()
        cases.append({
            "id": f"owned-{name}", "title": title, "description": "A small, owned fixture for explaining evidence selection.",
            "kind": "controlled", "repository": "Controlled fixture", "log": log,
            "error": "AssertionError", "history": history,
            "source": {"origin": "controlled_fixture", "sha256": hashlib.sha256(log.encode()).hexdigest()},
            "baseline": build_report(log, read_history(history_path)),
            "code": [{"path": "ledger/rules.py", "start_line": 1,
                      "text": (ROOT / "samples/trusted_repo/ledger/rules.py").read_text(),
                      "citation": "https://github.com/S-h-u-b-h-1/inferathon-ci-triage/blob/main/samples/trusted_repo/ledger/rules.py"}],
            "history_note": "Owned controlled history; this fixture is separate from the authentic upstream incidents.",
        })
    uncertain = load("submission/compliance-2026-12-05/uncertainty.json")
    cases.append({
        "id": "uncertainty-no-selector", "title": "Insufficient evidence", "kind": "uncertainty",
        "description": "A failed build with no named test or verified checkout. The agent abstains.",
        "repository": "Controlled uncertainty fixture", "error": "No test identifiers",
        "log": uncertain["source"]["text"], "source": uncertain["source"],
        "history": [], "baseline": uncertain["triage"], "code": [],
    })
    verification = load("submission/compliance-2026-12-05/verification.json")
    agent = load("submission/final/agent-comparison.json")
    ranking = load("submission/final/ranking-comparison.json")
    return {
        "schema_version": 1, "evidence_date": "2026-12-05", "benchmark_date": "2026-11-30",
        "engine_sha256": hashlib.sha256((ROOT / "src/citriage/core.py").read_bytes()).hexdigest(),
        "cases": cases, "safety": load("submission/compliance-2026-12-05/safety.json"),
        "verification": {k: verification[k] for k in ("tests", "demo_summary", "model", "sdk_version", "server_version", "observed_at_utc")},
        "benchmarks": {"agent": agent["summary"], "ranking": ranking["summary"], "repeats": agent["repeats"],
                       "score_calls": 138, "agent_score_calls": 48, "ranking_score_calls": 90,
                       "limitations": agent["limitations"]},
    }


if __name__ == "__main__":
    destination = ROOT / "web/data/demo.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(build(), separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Built {destination.relative_to(ROOT)} ({destination.stat().st_size:,} bytes)")
