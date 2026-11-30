"""Opt-in checks against the running local SIE server and a refused local socket."""

import os
from pathlib import Path
import socket

import pytest

from citriage.core import build_report


pytestmark = pytest.mark.skipif(os.environ.get("CITRIAGE_LIVE_SIE") != "1",
                                reason="set CITRIAGE_LIVE_SIE=1 with the local SIE server running")
ROOT = Path(__file__).resolve().parents[1]


def test_live_engine_scores_real_ci_and_preserves_citations():
    path = ROOT / "cases/real-ci/pytest-basetemp/job.log"
    fixture = build_report(path.read_text(encoding="utf-8"), [])
    scored = build_report(path.read_text(encoding="utf-8"), [], mode="sie")
    assert scored["sie"]["used"] and scored["sie"]["calls"] == 1
    assert scored["sie"]["http_attempts"][-1]["status"] == 200
    assert all(attempt["remote_forbidden"] and not attempt["authorization_present"]
               for attempt in scored["sie"]["http_attempts"])
    assert set(scored["candidate_tests"]) == set(fixture["candidate_tests"])
    assert {r["test"]: r["records"] for r in scored["recommendations"]} == {
        r["test"]: r["records"] for r in fixture["recommendations"]
    }


def test_actual_connection_refusal_returns_the_deterministic_plan():
    path = ROOT / "cases/real-ci/pytest-basetemp/job.log"
    log = path.read_text(encoding="utf-8")
    fixture = build_report(log, [])
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        endpoint = f"http://127.0.0.1:{unused.getsockname()[1]}"
        fallback = build_report(log, [], mode="sie", sie_endpoint=endpoint)
    assert fallback["sie"]["fallback"] and not fallback["sie"]["used"]
    assert fallback["sie"]["reason"] == "sie_unavailable"
    assert fallback["recommendations"] == fixture["recommendations"]
