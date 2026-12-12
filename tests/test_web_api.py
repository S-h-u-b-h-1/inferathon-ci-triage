"""Public adapter boundaries and parity with the published incident evidence."""
import json
import sys
from email.message import Message
from io import BytesIO
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from api.triage import InputError, analyze_payload, demo_data, evaluate_policy, handler


@pytest.mark.parametrize("case_id,count", [("pytest-basetemp", 2), ("pytest-terminal", 3), ("pytest-collection", 1)])
def test_real_incidents_match_saved_selectors_without_nested_pytest_leakage(case_id, count):
    case = next(c for c in demo_data()["cases"] if c["id"] == case_id)
    report = analyze_payload({"case_id": case_id})
    assert len(report["candidate_tests"]) == count
    assert set(report["candidate_tests"]) == set(case["recorded_triage"]["candidate_tests"])
    assert report["source_sha256"] == case["source"]["sha256"]
    assert report["website"]["analysis"] == "live_python"
    assert report["sie"]["used"] is False
    assert report["execution"]["status"] == "not_requested"


def test_controlled_history_and_uncertainty_remain_distinct():
    controlled = analyze_payload({"case_id": "owned-shipping"})
    assert controlled["evidence"]["historically_supported_tests"] == 1
    uncertain = analyze_payload({"case_id": "uncertainty-no-selector"})
    assert uncertain["status"] == "insufficient_evidence"
    assert uncertain["recommendations"] == []


def test_custom_input_does_not_receive_demo_history_or_execution():
    report = analyze_payload({"log": "FAILED tests/test_custom.py::test_x - AssertionError: wrong value"})
    assert report["candidate_tests"] == ["tests/test_custom.py::test_x"]
    assert report["evidence"]["historically_supported_tests"] == 0
    assert report["website"]["execution_available"] is False


def test_junit_failure_is_preserved_and_passing_test_excluded():
    log = '<testsuite><testcase file="tests/test_cart.py" name="test_a"><failure message="oops"/></testcase><testcase file="tests/test_cart.py" name="test_b"/></testsuite>'
    report = analyze_payload({"log": log, "source_format": "junit-xml"})
    assert report["candidate_tests"] == ["tests/test_cart.py::test_a"]


@pytest.mark.parametrize("payload", [None, [], {"log": ""}, {"log": 42}, {"case_id": "unknown"},
                                     {"log": "x", "source_format": "shell"},
                                     {"log": "x", "source_format": []},
                                     {"log": "x", "source_format": {}},
                                     {"log": "x", "source_format": None},
                                     {"log": "\ud800"},
                                     {"log": '<!DOCTYPE x [<!ENTITY y "z">]><testsuite/>', "source_format": "junit-xml"}])
def test_bad_input_fails_cleanly(payload):
    with pytest.raises(InputError):
        analyze_payload(payload)


def test_resource_limits_apply_before_ranking():
    with pytest.raises(InputError, match="too large"):
        analyze_payload({"log": "x" * (512 * 1024 + 1)})
    with pytest.raises(InputError, match="100 failed"):
        analyze_payload({"log": "\n".join(f"FAILED tests/test_x.py::test_{i}" for i in range(101))})


def test_safety_requests_are_evaluated_without_running_commands(monkeypatch):
    import subprocess
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("Public API executed a command"))
    result = analyze_payload({"action": "safety"})
    assert result["kind"] == "live_policy_evaluation"
    assert result["blocked"] == 6
    assert result["executed_commands"] == 0


def test_matching_plan_cannot_enable_public_execution():
    selector = "tests/test_x.py::test_a"
    result = evaluate_policy("execute_tests", {"selectors": [selector], "approved": True}, [selector])
    assert result["status"] == "local_runtime_required"
    assert result["executed_commands"] == 0


def test_http_adapter_rejects_invalid_json_and_exposes_real_engine():
    def request(body="", path="/api/triage", method="POST"):
        instance = handler.__new__(handler)
        instance.path = path
        instance.headers = Message()
        instance.headers["Content-Type"] = "application/json"
        instance.headers["Content-Length"] = str(len(body.encode()))
        instance.rfile, instance.wfile = BytesIO(body.encode()), BytesIO()
        result = {"headers": {}}
        instance.send_response = lambda status: result.update(status=status)
        instance.send_header = lambda key, value: result["headers"].update({key: value})
        instance.end_headers = lambda: None
        getattr(instance, f"do_{method}")()
        return result, json.loads(instance.wfile.getvalue())

    response, body = request("{broken")
    assert response["status"] == 400
    assert "error" in body
    response, body = request(json.dumps({"case_id": "pytest-basetemp"}))
    assert response["status"] == 200
    assert response["headers"]["Cache-Control"] == "no-store"
    assert len(body["candidate_tests"]) == 2
    response, body = request(path="/api/triage?case_id=pytest-terminal", method="GET")
    assert response["status"] == 200
    assert len(body["candidate_tests"]) == 3
    response, body = request(path="/api/triage?action=safety", method="GET")
    assert response["status"] == 200
    assert body["blocked"] == 6
    response, body = request(path="/api/triage?case_id=unknown", method="GET")
    assert response["status"] == 404
