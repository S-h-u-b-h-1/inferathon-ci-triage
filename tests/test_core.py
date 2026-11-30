import json
from pathlib import Path
from argparse import Namespace
from citriage.core import parse_ci_log, valid_selector, read_history, build_report, rank_with_sie, find_candidates, Failure
from citriage.executor import verify_in_copy
from citriage.cli import ROOT

HISTORY = ROOT / "samples" / "history" / "controlled.json"
REPO = ROOT / "samples" / "trusted_repo"


def test_parser_explicit_failure():
    r = parse_ci_log("FAILED tests/test_rules.py::test_shipping - AssertionError\n2 failed")
    assert len(r) == 1 and r[0].selector.endswith("::test_shipping")


def test_parser_rejects_untrusted_selector():
    assert parse_ci_log("FAILED ../../etc/passwd - bad") == []
    assert not valid_selector("tests/test_rules.py::test_shipping;curl")
    assert not valid_selector("/tmp/test.py::test_x")


def test_history():
    assert len(read_history(HISTORY)) == 3


def test_evidence_citation():
    r = build_report("FAILED tests/test_rules.py::test_shipping - AssertionError", read_history(HISTORY))
    assert r["recommendations"][0]["records"][0]["id"] == "OWN-001"
    assert r["status"] == "candidates"


def test_abstention_on_unfamiliar_failure():
    r = build_report("FAILED tests/test_unrelated.py::test_unknown - AssertionError", read_history(HISTORY), ci_only=False)
    assert r["status"] == "insufficient_evidence"
    assert r["recommendations"] == []


def test_no_approval_blocks():
    assert verify_in_copy(REPO, ["tests/test_rules.py::test_shipping"])["status"] == "blocked"


def test_path_traversal_blocks():
    assert verify_in_copy(REPO, ["../../etc/passwd"], approved=True)["status"] == "blocked"


def test_missing_selector_blocks():
    assert verify_in_copy(REPO, ["tests/test_absent.py::test_x"], approved=True)["status"] == "blocked"


def test_verified_passes_on_clean_code():
    r = verify_in_copy(REPO, ["tests/test_rules.py::test_shipping"], approved=True)
    assert r["status"] == "tests_passed"


def test_history_duplicate_rejected(tmp_path):
    payload = json.loads(HISTORY.read_text())
    payload["records"].append(dict(payload["records"][0]))
    path = tmp_path / "h.json"
    path.write_text(json.dumps(payload))
    import pytest
    with pytest.raises(ValueError):
        read_history(path)


def test_source_fingerprint_preserved():
    from citriage.core import sha256_file
    path = REPO / "ledger" / "rules.py"
    orig = sha256_file(path)
    verify_in_copy(REPO, ["tests/test_rules.py::test_pickup"], approved=True)
    assert sha256_file(path) == orig


def test_sie_keeps_evidence_tier(monkeypatch):
    # Unit-level SIE adapter test. Does NOT claim a live engine connection.
    import sys, types
    import pytest
    pytest.importorskip("httpx")
    pytest.importorskip("sie_sdk")
    class FakeItem:
        def __init__(self, id=None, text=""):
            self.id, self.text = id, text
    class FakeClient:
        def __init__(self, *args, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def score(self, model, query, items, **kwargs):
            return {"scores": [{"item_id": item.id, "score": float(i)} for i, item in enumerate(items)]}
    mod = types.ModuleType("sie_sdk")
    mod.SIEClient = FakeClient
    mod.SIEError = RuntimeError
    modtypes = types.ModuleType("sie_sdk.types")
    modtypes.Item = FakeItem
    monkeypatch.setitem(sys.modules, "sie_sdk", mod)
    monkeypatch.setitem(sys.modules, "sie_sdk.types", modtypes)
    # No eligible candidates -> deterministic.
    candidates = find_candidates([Failure("tests/test_rules.py::test_shipping", "", 1), Failure("tests/test_rules.py::test_pickup", "", 2)], read_history(HISTORY))
    result, telemetry = rank_with_sie(candidates, "broken tests", endpoint="http://127.0.0.1:18080", model="dummy")
    assert telemetry["used"] is True
    assert all(x.tier == 3 for x in result)
    assert result[0].test.endswith("test_shipping")


def test_traceback_paths_can_support_other_tests():
    from citriage.core import parse_trace_paths
    log = "FAILED tests/test_rules.py::test_shipping - assert False\nledger/rules.py:5: AssertionError"
    assert parse_trace_paths(log) == [("ledger/rules.py", 5)]
    report = build_report(log, read_history(HISTORY))
    assert len(report["recommendations"]) == 3
    assert report["recommendations"][0]["test"].endswith("test_shipping")
    assert any(r["evidence_tier"] == 2 for r in report["recommendations"][1:])


def test_chronology_blocks_future_records():
    log = "FAILED tests/test_rules.py::test_shipping - AssertionError"
    report = build_report(log, read_history(HISTORY), ci_time="2026-11-29T00:00:00Z", ci_only=False)
    assert report["status"] == "insufficient_evidence"
    assert report["chronology"]["checked"]


def test_history_requires_timestamp_offset(tmp_path):
    payload = json.loads(HISTORY.read_text())
    payload["records"][0]["timestamp"] = "2026-11-30T10:00:00"
    path = tmp_path / "history.json"
    path.write_text(json.dumps(payload))
    import pytest
    with pytest.raises(ValueError):
        read_history(path)


def test_test_failure_must_match_expected_ci_selector(tmp_path):
    import shutil
    from pathlib import Path
    checkout = tmp_path / "repo"
    shutil.copytree(REPO, checkout)
    target = checkout / "ledger" / "rules.py"
    target.write_text(target.read_text().replace("return total + 5", "return total + 7"))
    selected = ["tests/test_rules.py::test_surcharge"]
    unrelated = ["tests/test_rules.py::test_shipping"]
    report = verify_in_copy(checkout, selected, approved=True, expected_failures=unrelated)
    assert report["status"] == "other_or_unclassified_test_failure"
    assert report["observed_failing_tests"] == selected
    assert report["matched_ci_failures"] == []


def test_ci_only_evidence_is_traceable_without_curated_history():
    log = "FAILED tests/test_rules.py::test_pickup - AssertionError: name absent"
    report = build_report(log, [])
    assert report["status"] == "candidates"
    recommendation = report["recommendations"][0]
    assert recommendation["test"] == "tests/test_rules.py::test_pickup"
    assert recommendation["records"][0]["evidence_kind"] == "observed_current_ci"
    assert report["source_sha256"] in recommendation["records"][0]["source"]
    assert report["evidence"]["historically_supported_tests"] == 0
    assert report["limitations"]


def test_junit_failure_and_error_with_class_and_params():
    from citriage.core import parse_junit_xml
    xml = """<testsuite name='pytest'><testcase classname='tests.test_rules.TestRules'
    name='test_shipping[large]' file='tests/test_rules.py'><failure message='threshold'/></testcase>
    <testcase classname='tests.test_rules' name='test_pickup' file='tests/test_rules.py'><error message='broken'/></testcase>
    <testcase classname='tests.test_rules' name='test_good' file='tests/test_rules.py'/></testsuite>"""
    failures = parse_junit_xml(xml)
    assert [f.selector for f in failures] == [
        'tests/test_rules.py::TestRules::test_shipping[large]',
        'tests/test_rules.py::test_pickup',
    ]
    report = build_report(xml, [], source_format='junit-xml')
    assert report['source_format'] == 'junit-xml'
    assert len(report['recommendations']) == 2
    assert all(r['records'][0]['source'].startswith('junit-xml:sha256:') for r in report['recommendations'])


def test_junit_rejects_external_entity():
    from citriage.core import parse_junit_xml
    import pytest
    with pytest.raises(ValueError, match='DTD/entity'):
        parse_junit_xml('<!DOCTYPE x [ <!ENTITY ex SYSTEM "file:///etc/passwd"> ]><testsuite/>')


def test_no_ci_failures_stays_uncertain():
    report = build_report('================ 24 passed in 0.2s ================', [])
    assert report['status'] == 'insufficient_evidence'
    assert not report['recommendations']


def test_multiple_failures_cannot_blend_traceback_evidence():
    from citriage.core import Record
    record = Record('PRIOR', 'tests/test_other.py::test_other', ('ledger/rules.py',),
                    'a previous rule failure', 'public://old-job', '2026-01-01T00:00:00Z')
    log = ('FAILED tests/test_alpha.py::test_a - NameError: foo\n'
           'FAILED tests/test_beta.py::test_b - NameError: bar\n'
           'ledger/rules.py:12: NameError')
    report = build_report(log, [record])
    assert 'tests/test_other.py::test_other' not in [r['test'] for r in report['recommendations']]
    assert report['failure_groups'][0]['exception_type'] == 'NameError'
    assert report['failure_groups'][0]['count'] == 2
    assert report['evidence']['historically_supported_tests'] == 0


def test_benchmark_detects_changed_pinned_artifact(tmp_path):
    from citriage.benchmark import benchmark
    import hashlib
    import pytest
    sample = tmp_path / 'evidence.log'
    sample.write_text('FAILED tests/test_rules.py::test_shipping - AssertionError')
    manifest = tmp_path / 'manifest.json'
    data = {'schema_version':'1','cases':[{
        'id':'case-1','origin':'controlled','source_format':'pytest-log',
        'ci_artifact':{'path':'evidence.log','sha256':hashlib.sha256(sample.read_bytes()).hexdigest()},
        'expected_failing_tests':['tests/test_rules.py::test_shipping']
    }]}
    manifest.write_text(json.dumps(data))
    result = benchmark(manifest)
    assert result['top3_hits'] == 1
    sample.write_text(sample.read_text() + '\nchanged')
    with pytest.raises(ValueError, match='digest mismatch'):
        benchmark(manifest)


def test_benchmark_blocks_artifact_path_escape(tmp_path):
    from citriage.benchmark import benchmark
    import hashlib, pytest
    outside = tmp_path / 'outside.log'
    outside.write_text('FAILED tests/test_rules.py::test_shipping - AssertionError')
    base = tmp_path / 'pack'; base.mkdir()
    data = {'schema_version':'1','cases':[{
        'id':'case-1','origin':'controlled',
        'ci_artifact':{'path':'../outside.log','sha256':hashlib.sha256(outside.read_bytes()).hexdigest()},
        'expected_failing_tests':['tests/test_rules.py::test_shipping']
    }]}
    manifest = base / 'manifest.json'; manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='unsafe'):
        benchmark(manifest)


def test_runner_reports_read_only_full_checkout_fingerprint():
    report = verify_in_copy(REPO, ["tests/test_rules.py::test_shipping"], approved=True)
    assert report["status"] == "tests_passed"
    assert report["read_only"]["source_unchanged"] is True
    assert report["read_only"]["source_sha256_before"] == report["read_only"]["source_sha256_after"]


def test_approved_runner_matches_junit_ci_failure(tmp_path):
    import shutil
    checkout = tmp_path / 'repo'
    shutil.copytree(REPO, checkout)
    code = checkout/'ledger/rules.py'
    code.write_text(code.read_text().replace('return subtotal >= 100','return subtotal > 100'))
    report = verify_in_copy(checkout, ["tests/test_rules.py::test_shipping"], approved=True,
                             expected_failures=["tests/test_rules.py::test_shipping"])
    assert report['status'] == 'reproduced'
    assert report['matched_ci_failures'] == ["tests/test_rules.py::test_shipping"]
    assert report['read_only']['source_unchanged']


def test_timestamp_prefixed_github_actions_pytest_summary():
    log = ('2026-11-30T14:00:00.123Z \x1b[31mFAILED tests/test_rules.py::test_shipping'
           ' - AssertionError: incorrect threshold\x1b[0m\n'
           '2026-11-30T14:00:00.124Z ERROR tests/test_rules.py::test_pickup - NameError: missing')
    report = build_report(log, [])
    assert len(report['ci_failures']) == 2
    assert [x['selector'] for x in report['ci_failures']] == [
        'tests/test_rules.py::test_shipping', 'tests/test_rules.py::test_pickup'
    ]
    assert report['failure_groups'][0]['exception_type'] == 'AssertionError'
    assert report['failure_groups'][1]['exception_type'] == 'NameError'


def test_refuses_nonlocal_inference_before_connecting():
    from citriage.core import Candidate, Record
    import pytest
    r = Record('hist', 'tests/test_rules.py::test_shipping', ('ledger/rules.py',),
               'Prior failure','test://history','2026-01-01T00:00:00Z')
    choices = [Candidate('tests/test_rules.py::test_shipping', 2, (r,), ('path',)),
               Candidate('tests/test_rules.py::test_pickup', 2, (r,), ('path',))]
    with pytest.raises(ValueError, match='loopback'):
        rank_with_sie(choices, 'test', endpoint='https://untrusted.example/api', model='model')
