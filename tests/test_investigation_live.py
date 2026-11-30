"""Opt-in end-to-end integration using actual local SIE and prepared Docker images."""

from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from citriage.investigation import investigate, save_report


pytestmark = pytest.mark.skipif(os.environ.get("CITRIAGE_AGENT_E2E") != "1",
                                reason="set CITRIAGE_AGENT_E2E=1 with SIE running and trusted images prepared")
ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("case_id", ["pytest-basetemp", "pytest-terminal", "pytest-collection"])
def test_real_incident_full_workflow_with_live_tools_and_immutable_outputs(case_id):
    report = investigate(ROOT, case_id, mode="sie", execute=True, approved=True)
    path = save_report(ROOT, report)
    assert report["diagnosis"]["status"] == "failure_reproduced", report["diagnosis"]
    assert not report["diagnosis"]["fix_applied"] and not report["diagnosis"]["root_cause_verified"]
    assert report["context"]["code"] and report["context"]["git_diff"]["files"]
    assert report["integrity"]["inputs_unchanged"] and report["integrity"]["git_index_unchanged"]
    assert report["execution"]["peak_test_process_rss_kib"] > 0
    assert report["execution"]["command"][report["execution"]["command"].index("--") + 1:] == report["plan"]["selectors"]
    for entry in report["outputs"].values():
        assert sha256((path.parent / entry["path"]).read_bytes()).hexdigest() == entry["sha256"]
    saved = json.loads(path.read_text())
    assert saved["diagnosis"] == report["diagnosis"]
    if len(report["triage"]["candidate_tests"]) > 1:
        assert report["triage"]["sie"]["used"]
