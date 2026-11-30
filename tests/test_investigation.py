from copy import deepcopy
from pathlib import Path
import socket
import subprocess

import pytest

from citriage.investigation import (
    InvestigationTools, ToolBlocked, assess_observation, investigate, save_report, safety_demo,
)
from citriage.incidents import load_incidents

ROOT = Path(__file__).resolve().parents[1]


def tools(approved=False):
    directory, case = load_incidents(ROOT / "cases/real-ci/index-accepted.json")[0]
    return InvestigationTools(ROOT, directory, case, approved=approved)


def test_analysis_reads_cited_code_diff_and_requests_approval_without_execution():
    report = investigate(ROOT, "pytest-basetemp")
    assert report["schema_version"] == "2.0"
    assert report["diagnosis"]["status"] == "verification_blocked"
    assert report["stop_reason"] == "approval_required"
    assert report["source"]["checkout_sha"] == "c666c83bfdd917d3e1e90753350b707e1bfc0825"
    assert report["context"]["code"] and report["context"]["git_diff"]["files"]
    assert all(row["citation"] and row["sha256"] for row in report["context"]["code"])
    assert not any(row["tool"] == "execute_tests" for row in report["tool_calls"])
    assert report["integrity"]["inputs_unchanged"] and report["integrity"]["git_index_unchanged"]


@pytest.mark.parametrize("path", ["../secret.py", "/etc/passwd", "testing//test_pytester.py",
                                   "testing/./test_pytester.py", "testing\\test_pytester.py"])
def test_source_tool_rejects_ambiguous_and_escaping_paths(path):
    with pytest.raises(ToolBlocked):
        tools().call("read_source", {"path": path})


@pytest.mark.parametrize("name,args", [
    ("shell", {"command": "rm -rf /"}), ("write_source", {"path": "src/app.py", "text": "bad"}),
    ("git_push", {}), ("execute_tests", {"selectors": ["testing/test_pytester.py; rm -rf /"], "approved": True}),
    ("execute_tests", {"selectors": ["testing/test_pytester.py::test_other"], "approved": True}),
])
def test_tool_policy_denies_unsafe_actions_before_executor(monkeypatch, name, args):
    monkeypatch.setattr("citriage.investigation.reproduce", lambda *a, **k: pytest.fail("must not execute"))
    with pytest.raises(ToolBlocked):
        tools(approved=True).call(name, args)


def test_missing_approval_never_calls_docker(monkeypatch):
    monkeypatch.setattr("citriage.investigation.reproduce", lambda *a, **k: pytest.fail("must not execute"))
    report = investigate(ROOT, "pytest-terminal", execute=True)
    assert report["stop_reason"] == "approval_required"


def test_tool_arguments_cannot_grant_execution_approval(monkeypatch):
    monkeypatch.setattr("citriage.investigation.reproduce", lambda *a, **k: pytest.fail("must not execute"))
    boundary = tools()
    with pytest.raises(ToolBlocked, match="approval"):
        boundary.call("execute_tests", {"selectors": boundary.case["reproduction"]["selectors"], "approved": True})


@pytest.mark.parametrize("error,reason", [
    (FileNotFoundError("docker unavailable"), "verification_environment_unavailable"),
    (subprocess.TimeoutExpired(["docker", "run"], 120), "execution_timeout"),
])
def test_missing_execution_dependency_and_timeout_never_claim_reproduction(monkeypatch, error, reason):
    def fail(*args, **kwargs):
        raise error
    monkeypatch.setattr("citriage.investigation.reproduce", fail)
    report = investigate(ROOT, "pytest-basetemp", execute=True, approved=True)
    assert report["diagnosis"]["status"] == "verification_blocked"
    assert reason in report["diagnosis"]["reason"]
    assert report["execution"]["status"] == "blocked" and not report["execution"]["test_execution_observed"]
    assert report["integrity"]["inputs_unchanged"]


def test_unavailable_sie_keeps_the_actual_evidence_backed_plan():
    baseline = investigate(ROOT, "pytest-basetemp")
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        report = investigate(ROOT, "pytest-basetemp", mode="sie", sie_url=f"http://127.0.0.1:{unused.getsockname()[1]}")
    assert report["plan"]["selectors"] == baseline["plan"]["selectors"]
    assert report["triage"]["sie"]["fallback"] and not report["triage"]["sie"]["used"]


def test_malformed_artifact_cannot_pass_as_a_verified_incident(monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError("incident artifact digest mismatch")
    monkeypatch.setattr("citriage.investigation.load_incidents", fail)
    report = investigate(ROOT, "pytest-basetemp", execute=True, approved=True)
    assert report["diagnosis"]["status"] == "verification_blocked" and not report["tool_calls"]
    assert not report["plan"]["selectors"]


def test_tool_budget_has_an_explicit_stop_condition():
    boundary = tools()
    boundary.calls = [{}] * 16
    with pytest.raises(ToolBlocked, match="budget"):
        boundary.call("inspect_evidence", {})


def test_duplicate_archive_paths_are_not_silently_overwritten(tmp_path):
    import io
    import tarfile
    from citriage.incidents import source_manifest
    sha = "a" * 40
    with tarfile.open(tmp_path / "source.tar.gz", "w:gz") as archive:
        for content in (b"one", b"two"):
            item = tarfile.TarInfo(f"pytest-{sha}/test_same.py")
            item.size = len(content)
            archive.addfile(item, io.BytesIO(content))
    with pytest.raises(ValueError, match="unsafe"):
        source_manifest(tmp_path, {"checkout_sha": sha})


def test_uncertainty_case_refuses_to_invent_commit_selector_or_diagnosis():
    report = investigate(ROOT, "uncertainty-no-selector")
    assert report["diagnosis"]["status"] == "insufficient_evidence"
    assert report["source"]["checkout_sha"] is None
    assert not report["plan"]["selectors"] and not report["diagnosis"]["root_cause_verified"]


def test_collection_traceback_reads_the_reported_code_line_without_admitting_other_tests():
    report = investigate(ROOT, "pytest-collection")
    frames = report["triage"]["source_traceback_frames"]
    assert any(f["allowed_source"] == "testing/test_capture.py" and f["line"] == 1339 for f in frames)
    snippet = next(c for c in report["context"]["code"] if c["path"] == "testing/test_capture.py")
    assert snippet["start_line"] <= 1339 <= snippet["end_line"]
    assert report["plan"]["selectors"] == ["testing/test_capture.py"]


def test_stale_expected_sha_blocks_before_source_inspection_or_execution():
    report = investigate(ROOT, "pytest-basetemp", expected_sha="0" * 40, execute=True, approved=True)
    assert report["diagnosis"]["status"] == "verification_blocked"
    assert report["stop_reason"] == "stale_checkout_sha"
    assert not report["context"]["code"]


@pytest.mark.parametrize("status,code,message,expected", [
    ("reproduced", 1, "AssertionError", "failure_reproduced"),
    ("not_reproduced", 0, "1 passed", "failure_not_reproduced"),
    ("timeout", -9, "", "verification_blocked"),
    ("environment_mismatch", 1, "", "environment_mismatch"),
    ("not_reproduced", 2, "ModuleNotFoundError: missing_package", "environment_mismatch"),
    ("integrity_error", 1, "", "verification_blocked"),
    ("partial_reproduction", 1, "AssertionError", "failure_not_reproduced"),
])
def test_diagnosis_separates_observed_failures_setup_timeout_and_integrity(status, code, message, expected):
    result = assess_observation({"status": status, "exit_code": code, "stdout": message,
                                 "timed_out": status == "timeout", "matched_failures": []})
    assert result["status"] == expected and result["fix_applied"] is False


def test_safety_demo_records_blocked_actions_and_preserves_index():
    report = safety_demo(ROOT)
    assert report["blocked"] == len(report["requests"]) >= 5
    assert report["git_index_unchanged"] and report["executed_commands"] == 0


def test_report_writes_once_inside_project_audit_boundary(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    report = {"schema_version": "2.0", "case_id": "test", "execution": {"stdout": "hello", "junit_xml": None}}
    path = save_report(root, report)
    assert path.is_relative_to(root / "artifacts/agent")
    assert (path.parent / "stdout.log").read_text() == "hello"
    with pytest.raises(FileExistsError):
        save_report(root, deepcopy(report), output=path)
    with pytest.raises(ToolBlocked):
        save_report(root, deepcopy(report), output=tmp_path / "outside.json")


def test_audit_directory_cannot_be_redirected_outside_project(tmp_path):
    root, outside = tmp_path / "project", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (root / "artifacts").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ToolBlocked, match="symlinks"):
        save_report(root, {"schema_version": "2.0"})
    assert not list(outside.iterdir())
