import pytest

from citriage.core import parse_ci_log, valid_selector
from citriage.github_capture import checkout_from_log


def test_final_summary_excludes_pytester_nested_failures_and_keeps_real_lines():
    lines = [
        "FAILED test_generated.py::test_inner - assert False",
        "================ short test summary info ================",
        "FAILED testing/test_outer.py::test_session[inprocess] - AssertionError: counts",
        "FAILED testing/test_outer.py::test_session[subprocess] - AssertionError: counts",
    ]
    text = "\n".join(f"2026-11-30T10:00:00.123Z {line}" for line in lines)
    failures = parse_ci_log(text)
    assert [f.selector for f in failures] == [
        "testing/test_outer.py::test_session[inprocess]",
        "testing/test_outer.py::test_session[subprocess]",
    ]
    assert [f.log_line for f in failures] == [3, 4]


def test_real_pytest_parameter_ids_are_preserved_as_single_arguments():
    selector = "testing/test_terminal.py::test_summary[f-failed--assert False]"
    failure, = parse_ci_log(f"FAILED {selector} - ValueError: no report")
    assert failure.selector == selector
    assert failure.message == "ValueError: no report"
    assert valid_selector(selector)


@pytest.mark.parametrize("selector", [
    "../test_escape.py::test_one", "/test_escape.py::test_one", "test_file.py\n",
    "test_file.py::test_one[bad\nparameter]", "-p.py::test_one;rm",
])
def test_selector_rejects_unsafe_paths_and_controls(selector):
    assert not valid_selector(selector)


def test_checkout_proof_requires_command_and_rejects_conflicting_checkouts():
    sha = "a" * 40
    text = f"2026-11-30T10:00:00Z [command]/usr/bin/git log -1 --format=%H\n2026-11-30T10:00:01Z {sha}\n"
    assert checkout_from_log(text) == {"sha": sha, "command_line": 1, "sha_line": 2}
    with pytest.raises(ValueError, match="missing or ambiguous"):
        checkout_from_log(sha)
    with pytest.raises(ValueError, match="missing or ambiguous"):
        checkout_from_log(text + text.replace(sha, "b" * 40))


def test_spoofed_sha_in_test_output_cannot_replace_checkout_step():
    from citriage.github_capture import verify_checkout_step
    sha = "a" * 40
    text = f"2026-11-30T10:00:01Z [command]/usr/bin/git log -1 --format=%H\n2026-11-30T10:00:02.5Z {sha}\n"
    job = {"steps": [{"name": "Run actions/checkout@known", "conclusion": "success",
                      "started_at": "2026-11-30T10:00:01Z", "completed_at": "2026-11-30T10:00:02Z"}]}
    proof = checkout_from_log(text)
    verify_checkout_step(text, proof, job)
    later = text.replace("10:00:02.5Z", "10:01:02.5Z")
    with pytest.raises(ValueError, match="outside"):
        verify_checkout_step(later, proof, job)


def test_junit_keeps_exception_type_when_message_has_only_assertion_details():
    from citriage.core import parse_junit_xml
    xml = '<testsuite><testcase classname="testing.test_api" name="test_one"><failure type="AssertionError" message="assert 1 == 2"/></testcase></testsuite>'
    failure, = parse_junit_xml(xml)
    assert failure.selector == "testing/test_api.py::test_one"
    assert failure.message == "AssertionError: assert 1 == 2"


def test_collection_errors_require_an_explicit_module_and_matching_traceback():
    log = """____________ ERROR collecting testing/test_broken.py ____________
E   IndentationError: expected an indented block
____________ ERROR collecting testing/test_other.py _____________
E   ImportError: cannot import specific_name
================ short test summary info ================
ERROR testing/test_broken.py
ERROR testing/test_other.py
"""
    failures = parse_ci_log(log)
    assert [(f.selector, f.message) for f in failures] == [
        ("testing/test_broken.py", "IndentationError: expected an indented block"),
        ("testing/test_other.py", "ImportError: cannot import specific_name"),
    ]
    failure, = parse_ci_log("E   IndentationError: unrelated\nERROR testing/test_broken.py")
    assert failure.message == "test failed"


def test_pinned_incidents_have_independent_commits_and_matching_failure_evidence():
    from pathlib import Path
    from citriage.incidents import load_incidents
    index = Path(__file__).resolve().parents[1] / "cases/real-ci/index-accepted.json"
    cases = load_incidents(index)
    assert len(cases) == 3
    assert len({case["checkout_sha"] for _, case in cases}) == 3
    assert all(case["checkout_sha"] != case["run_head_sha"] for _, case in cases)
    assert all(1 <= len(case["expected_failures"]) <= 3 for _, case in cases)


def test_incident_index_and_manifest_reject_tampering(tmp_path):
    from pathlib import Path
    from citriage.incidents import load_incidents, validate_case
    from hashlib import sha256
    index = tmp_path / "index.json"
    index.write_text('{"schema_version": 1, "cases": []}')
    with pytest.raises(ValueError, match="index digest mismatch"):
        load_incidents(index)
    file = Path(__file__).resolve().parents[1] / "cases/real-ci/pytest-basetemp/manifest.json"
    expected = sha256(file.read_bytes()).hexdigest()
    bad = tmp_path / "manifest.json"
    bad.write_bytes(file.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="manifest digest mismatch"):
        validate_case(bad, expected)


def test_checksum_cannot_substitute_a_different_checkout_identity(tmp_path):
    from hashlib import sha256
    import json
    from pathlib import Path
    import shutil
    from citriage.incidents import validate_case
    original = Path(__file__).resolve().parents[1] / "cases/real-ci/pytest-basetemp"
    copy = tmp_path / "incident"
    shutil.copytree(original, copy)
    manifest = copy / "manifest.json"
    data = json.loads(manifest.read_text())
    data["checkout_sha"] = data["run_head_sha"]
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="checkout identity mismatch"):
        validate_case(manifest, sha256(manifest.read_bytes()).hexdigest())


def test_source_archive_refuses_symlinks_and_parent_escape(tmp_path):
    import tarfile
    from citriage.incidents import source_manifest
    sha = "a" * 40
    with tarfile.open(tmp_path / "source.tar.gz", "w:gz") as archive:
        item = tarfile.TarInfo(f"pytest-{sha}/escape")
        item.type = tarfile.SYMTYPE
        item.linkname = "/etc/passwd"
        archive.addfile(item)
    with pytest.raises(ValueError, match="unsafe"):
        source_manifest(tmp_path, {"checkout_sha": sha})


def test_incident_execution_requires_approval_before_touching_docker():
    from pathlib import Path
    from citriage.incidents import prepare_image, reproduce
    for action in (prepare_image, reproduce):
        with pytest.raises(ValueError, match="approval"):
            action(Path("absent"), {}, approved=False)


def test_collection_reproduction_requires_original_module_exception_and_exit():
    from citriage.incidents import observation_status
    case = {"expected_failures": [{"test": "testing/test_capture.py", "exception": "IndentationError"}]}
    observation = {
        "stdout": "_____ ERROR collecting testing/test_capture.py _____\nE   IndentationError: broken\n"
                  "===== short test summary info =====\nERROR testing/test_capture.py\n",
        "junit_xml": None, "exit_code": 2, "timed_out": False,
        "source_sha256_before": "same", "source_sha256_after": "same", "installed_source_mismatches": [],
    }
    assert observation_status(case, observation) == ("reproduced", ["testing/test_capture.py"])
    bad = dict(observation, stdout=observation["stdout"].replace("IndentationError", "ImportError"))
    assert observation_status(case, bad) == ("not_reproduced", [])
    assert observation_status(case, dict(observation, exit_code=0))[0] != "reproduced"
    assert observation_status(case, dict(observation, installed_source_mismatches=["src/_pytest/foo.py"]))[0] == "integrity_error"


def test_partial_reproduction_retains_the_missing_original_failure():
    from citriage.incidents import observation_status
    case = {"expected_failures": [
        {"test": "tests/test_example.py::test_one", "exception": "ValueError"},
        {"test": "tests/test_example.py::test_two", "exception": "AssertionError"},
    ]}
    observation = {
        "junit_xml": '<testsuite><testcase classname="tests.test_example" name="test_one">'
                     '<failure type="ValueError" message="closed"/></testcase></testsuite>',
        "exit_code": 1, "timed_out": False, "source_sha256_before": "same", "source_sha256_after": "same",
        "installed_source_mismatches": [],
    }
    assert observation_status(case, observation) == ("partial_reproduction", ["tests/test_example.py::test_one"])
