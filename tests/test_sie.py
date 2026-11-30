"""Use the actual SDK with an HTTP transport stub. Live evidence is separate."""

import json
from pathlib import Path

import pytest

httpx = pytest.importorskip("httpx")
pytest.importorskip("sie_sdk")
import msgpack

from citriage import core


MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
URL = "http://127.0.0.1:18080"


def choices(count=3):
    result = []
    for n in range(count):
        test = f"tests/test_example.py::test_{n}"
        record = core.Record(f"record-{n}", test, ("app/example.py",), f"error context {n}",
                             f"test://{n}", "2026-01-01T00:00:00Z")
        result.append(core.Candidate(test, 3 if n == 0 else 2, (record,), ("verified path",)))
    return result


def mock_engine(monkeypatch, transform=None, error=None):
    requests = []
    real_client = httpx.Client

    def respond(request):
        requests.append(request)
        if error:
            raise error
        body = msgpack.unpackb(request.content, raw=False)
        scores = [{"item_id": item["id"], "score": float(n)}
                  for n, item in enumerate(body["items"])]
        for rank, item in enumerate(reversed(scores)):
            item["rank"] = rank
        result = {"model": MODEL, "scores": list(reversed(scores))}
        data = transform(result) if transform else result
        return httpx.Response(200, content=msgpack.packb(data, use_bin_type=True),
                              headers={"content-type": "application/msgpack"})

    def client(**kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return real_client(**kwargs, transport=httpx.MockTransport(respond))

    monkeypatch.setattr(httpx, "Client", client)
    return requests


def test_actual_sdk_request_stable_ids_provenance_tiers_and_no_credentials(monkeypatch):
    monkeypatch.setenv("SIE_API_KEY", "must-never-send")
    monkeypatch.setenv("HTTP_PROXY", "http://untrusted.example:99")
    requests = mock_engine(monkeypatch)
    inputs = choices()
    ranked, info = core.rank_with_sie(inputs, "observed error", endpoint=URL, model=MODEL)
    assert info["used"] and info["calls"] == 1 and not info["fallback"]
    assert [c.test for c in ranked] == [inputs[0].test, inputs[2].test, inputs[1].test]
    assert len(requests) == 1 and "authorization" not in requests[0].headers
    assert requests[0].headers["X-SIE-Remote"] == "forbid"
    assert requests[0].url.host == "127.0.0.1"
    assert info["query"] == "observed error" and info["duration_ms"] > 0
    assert info["http_attempts"][0]["status"] == 200
    assert info["input_candidates"][1]["record_ids"] == ["record-1"]
    _, second = core.rank_with_sie(list(reversed(inputs)), "observed error", endpoint=URL, model=MODEL)
    assert {c["test"]: c["id"] for c in info["input_candidates"]} == {
        c["test"]: c["id"] for c in second["input_candidates"]
    }


@pytest.mark.parametrize("change", [
    lambda r: {**r, "scores": r["scores"][:-1]},
    lambda r: {**r, "scores": [r["scores"][0]] * 3},
    lambda r: {**r, "scores": [{**s, "item_id": "unsupported"} for s in r["scores"]]},
    lambda r: {**r, "scores": [{**s, "score": float("nan")} for s in r["scores"]]},
    lambda r: {**r, "scores": None},
    lambda r: {**r, "model": "wrong-model"},
])
def test_invalid_response_preserves_deterministic_order(monkeypatch, change):
    mock_engine(monkeypatch, transform=change)
    inputs = choices()
    ranked, info = core.rank_with_sie(inputs, "failure", endpoint=URL, model=MODEL)
    assert ranked == inputs
    assert info["fallback"] and not info["used"] and info["calls"] == 0
    assert info["reason"] == "invalid_sie_response"


def test_stopped_service_falls_back_without_retries(monkeypatch):
    requests = mock_engine(monkeypatch, error=httpx.ConnectError("service down"))
    inputs = choices()
    ranked, info = core.rank_with_sie(inputs, "failure", endpoint=URL, model=MODEL)
    assert ranked == inputs and info["fallback"] and info["reason"] == "sie_unavailable"
    assert not info["used"] and len(requests) == 1


def test_read_timeout_uses_the_same_visible_fallback(monkeypatch):
    requests = mock_engine(monkeypatch, error=httpx.ReadTimeout("slow model"))
    ranked, info = core.rank_with_sie(choices(), "failure", endpoint=URL, model=MODEL)
    assert ranked == choices() and info["fallback"] and not info["used"]
    assert len(requests) == 1


@pytest.mark.parametrize("endpoint", [
    "https://outside.example", "http://127.0.0.1.evil.example",
    "http://user:secret@127.0.0.1:18080", URL + "/redirect", URL + "?target=outside",
])
def test_remote_and_ambiguous_endpoints_are_rejected_before_connecting(monkeypatch, endpoint):
    requests = mock_engine(monkeypatch)
    with pytest.raises(ValueError, match="loopback"):
        core.rank_with_sie(choices(), "failure", endpoint=endpoint, model=MODEL)
    assert not requests


def test_score_payload_is_bounded_and_does_not_admit_new_tests(monkeypatch):
    requests = mock_engine(monkeypatch)
    inputs = choices(30)
    ranked, info = core.rank_with_sie(inputs, "x" * 6000, endpoint=URL, model=MODEL)
    body = msgpack.unpackb(requests[0].content, raw=False)
    assert len(body["items"]) == 24 and len(info["query"]) == 3000
    assert info["not_scored"] == 6 and ranked[24:] == inputs[24:]
    assert {c.test for c in ranked} == {c.test for c in inputs}


def test_ci_query_contains_failure_evidence_and_excludes_cleanup_text(monkeypatch):
    requests = mock_engine(monkeypatch)
    log = ("FAILED tests/test_example.py::test_0 - ValueError: closed stream\n"
           "FAILED tests/test_example.py::test_1 - ValueError: invalid environment\n"
           "post checkout cleanup sentinel")
    report = core.build_report(log, [], mode="sie")
    query = report["sie"]["query"]
    assert "ValueError: closed stream" in query and "cleanup sentinel" not in query
    assert report["sie"]["used"] and len(requests) == 1


def test_keyword_similarity_without_supported_relationship_stays_ineligible(monkeypatch):
    requests = mock_engine(monkeypatch)
    record = core.Record("unsupported", "tests/test_other.py::test_one", ("unrelated/module.py",),
                         "ValueError closed stream", "test://record", "2026-01-01T00:00:00Z")
    report = core.build_report("FAILED tests/test_unknown.py::test_new - ValueError: closed stream",
                               [record], mode="sie", ci_only=False)
    assert report["status"] == "insufficient_evidence" and not report["recommendations"]
    assert not requests


def test_reordered_execution_rejects_unapproved_selector_before_docker():
    from citriage.incidents import reproduce
    case = {"reproduction": {"selectors": ["tests/test_one.py::test_one"]}}
    with pytest.raises(ValueError, match="approved incident"):
        reproduce(Path("unused"), case, approved=True, selected_tests=["tests/test_other.py::test_other"])
