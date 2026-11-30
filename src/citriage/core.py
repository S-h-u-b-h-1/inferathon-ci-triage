"""Conservative CI log triage and evidence selection (no source execution)."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns
from urllib.parse import urlsplit
from typing import Any

SELECTOR = re.compile(r"^(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.py(?:::[A-Za-z0-9_]+)*(?:\[[^\r\n]+\])?$")
FAIL_LINE = re.compile(r"^(?:FAILED|ERROR)\s+(.+?)(?:\s+-\s+(.*))?$")
PY_TRACE = re.compile(r"(?P<path>(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+\.py):(?P<line>\d+)(?::|\s|$)")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
GITHUB_LINE_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\s+")
ERROR_WORDS = re.compile(r"[a-z][a-z0-9_]{2,}")
EXCEPTION = re.compile(r"\b([A-Za-z_][A-Za-z_0-9]*(?:Error|Exception|Failure))\b")


@dataclass(frozen=True)
class Failure:
    selector: str
    message: str
    log_line: int


@dataclass(frozen=True)
class Record:
    id: str
    test: str
    paths: tuple[str, ...]
    summary: str
    source: str
    timestamp: str
    evidence_kind: str = "historical"


@dataclass(frozen=True)
class Candidate:
    test: str
    tier: int
    records: tuple[Record, ...]
    reasons: tuple[str, ...]


def valid_selector(text: str) -> bool:
    path = text.split("::", 1)[0]
    return (text.isascii() and text.isprintable() and len(text) <= 1000
            and bool(SELECTOR.fullmatch(text)) and ".." not in path and not path.startswith("/"))


def parse_ci_log(text: str) -> list[Failure]:
    """Read the final pytest summary, excluding captured nested pytest sessions."""
    results: dict[str, Failure] = {}
    collection_errors = {}
    collecting = None
    for n, line in enumerate(text.splitlines(), 1):
        normalized = GITHUB_LINE_PREFIX.sub("", ANSI.sub("", line.strip()))
        header = re.fullmatch(r"_+ ERROR collecting (.+\.py) _+", normalized)
        if header and valid_selector(header[1]):
            collecting = header[1]
        elif re.fullmatch(r"[_=]{3,}.*[_=]{3,}", normalized):
            collecting = None
        if collecting:
            error = re.fullmatch(r"E\s+([A-Za-z_][A-Za-z_0-9.]*(?:Error|Exception):.*)", normalized)
            if error:
                collection_errors[collecting] = error[1]
        if re.fullmatch(r"=+ short test summary info =+", normalized):
            results.clear()
            continue
        found = FAIL_LINE.match(normalized)
        if not found:
            continue
        selector = found.group(1).strip()
        if valid_selector(selector):
            message = found.group(2) or collection_errors.get(selector) or "test failed"
            results[selector] = Failure(selector, message[:500], n)
    return list(results.values())



def parse_junit_xml(text: str) -> list[Failure]:
    """Normalize explicit failures in saved JUnit XML. Never infer test outcomes."""
    # stdlib ElementTree never fetches external entities. Reject declarations
    # anyway to avoid expansion attacks in archived reports.
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ValueError("JUnit DTD/entity declarations are not permitted")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"invalid JUnit XML: {exc}") from exc
    if root.tag not in {"testsuites", "testsuite"}:
        raise ValueError("JUnit root must be testsuites or testsuite")
    results: dict[str, Failure] = {}
    for tc in root.iter("testcase"):
        outcome = tc.find("failure")
        if outcome is None:
            outcome = tc.find("error")
        if outcome is None:
            continue
        file = tc.get("file", "")
        cls = tc.get("classname", "")
        name = tc.get("name", "")
        if not file and cls:
            # Only reconstruct a path from a class-free module name.
            modules = cls.split(".")
            if modules and modules[-1].startswith("Test"):
                file = "/".join(modules[:-1]) + ".py"
            else:
                file = cls.replace(".", "/") + ".py"
        class_suffix = ""
        if cls and cls.split(".")[-1].startswith("Test"):
            class_suffix = "::" + cls.split(".")[-1]
        selector = f"{file}{class_suffix}::{name}"
        if valid_selector(selector):
            message = (outcome.get("message") or (outcome.text or "").strip() or "test failed")[:500]
            exception = outcome.get("type")
            if exception and exception not in message:
                message = f"{exception}: {message}"[:500]
            results[selector] = Failure(selector, message, 0)
    return list(results.values())


def current_ci_records(failures: list[Failure], source_text: str, *,
                       source_format: str, ci_time: str | None) -> list[Record]:
    """A failed test named by CI is evidence for re-running THAT test only."""
    digest = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
    records = []
    for idx, f in enumerate(failures, 1):
        frag = f"L{f.log_line}" if f.log_line else f"testcase-{idx}"
        records.append(Record(
            id=f"CI-{digest[:12]}-{idx:03d}", test=f.selector,
            paths=(f.selector.split("::", 1)[0],),
            summary=f.message,
            source=f"{source_format}:sha256:{digest}#{frag}",
            timestamp=ci_time or "not-provided",
            evidence_kind="observed_current_ci",
        ))
    return records


def parse_trace_paths(text: str) -> list[tuple[str, int]]:
    """Find explicit, repo-relative Python frames in saved CI output."""
    paths: dict[str, int] = {}
    for line in text.splitlines():
        matched = PY_TRACE.search(line)
        if matched:
            path = matched.group("path")
            if ".." not in path and not path.startswith("/"):
                paths[path] = int(matched.group("line"))
    return sorted(paths.items())


def _parsed_timestamp(value: str) -> datetime:
    try:
        ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as e:
        raise ValueError(f"invalid timestamp: {value}") from e
    if ts.tzinfo is None:
        raise ValueError("history timestamps must include UTC offset")
    return ts.astimezone(timezone.utc)


def _tokens(s: str) -> set[str]:
    return set(ERROR_WORDS.findall(s.lower())) - {"test", "failed", "error", "assert", "line", "expected", "actual"}


def read_history(path: Path) -> list[Record]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("records"), list):
        raise ValueError("history must contain a 'records' array")
    seen: set[str] = set()
    records: list[Record] = []
    for entry in data["records"]:
        if not isinstance(entry, dict):
            raise ValueError("each record must be an object")
        ident = entry.get("id", "")
        test = entry.get("test", "")
        paths = entry.get("paths", [])
        if not isinstance(ident, str) or not ident or ident in seen:
            raise ValueError("record IDs must be nonempty and unique")
        if not isinstance(test, str) or not valid_selector(test):
            raise ValueError(f"invalid test selector for {ident}")
        if not isinstance(paths, list) or not all(isinstance(s, str) and s and not s.startswith("/") and ".." not in s for s in paths):
            raise ValueError(f"invalid source paths for {ident}")
        for key in ("summary", "source", "timestamp"):
            if not isinstance(entry.get(key), str) or not entry[key]:
                raise ValueError(f"missing {key} for {ident}")
        _parsed_timestamp(entry["timestamp"])
        seen.add(ident)
        records.append(Record(ident, test, tuple(paths), entry["summary"], entry["source"], entry["timestamp"]))
    return records


def find_candidates(failures: list[Failure], history: list[Record], trace_paths: list[tuple[str, int]] | None = None) -> list[Candidate]:
    """Candidates must cite actual history; exact selector or path/issue overlap."""
    found: dict[str, tuple[int, list[Record], list[str]]] = {}
    for record in history:
        tier = 0
        reasons: list[str] = []
        for failure in failures:
            if record.test == failure.selector:
                value = 4 if record.evidence_kind == "observed_current_ci" else 3
                tier = max(tier, value)
                locator = f"line {failure.log_line}" if failure.log_line else "JUnit testcase"
                reasons.append(f"CI directly reports failed selector {failure.selector} ({locator})" if value == 4 else f"Historical record matches CI failed selector {failure.selector} ({locator})")
            elif any(p == failure.selector.split("::", 1)[0] for p in record.paths):
                tier = max(tier, 2)
                reasons.append(f"recorded path for failing selector {failure.selector}")
            elif len(_tokens(failure.message) & _tokens(record.summary)) >= 2:
                # A text match alone is not enough evidence to execute a test.
                reasons.append("provisional text similarity only (not eligible)")
        for trace_path, trace_line in (trace_paths or []) if record.evidence_kind == "historical" else []:
            for source_path in record.paths:
                # Require at least one directory; same basename is not enough.
                if "/" in source_path and (trace_path == source_path or trace_path.endswith("/" + source_path)):
                    tier = max(tier, 2)
                    reasons.append(f"CI traceback {trace_path}:{trace_line} matches historical source {source_path}")
        if tier == 0:
            continue
        old = found.get(record.test)
        if old is None:
            found[record.test] = (tier, [record], reasons)
        else:
            old_tier, recs, old_reasons = old
            recs.append(record)
            old_reasons.extend(reasons)
            found[record.test] = (max(tier, old_tier), recs, old_reasons)
    results = [Candidate(test, t, tuple(recs), tuple(dict.fromkeys(reasons)))
               for test, (t, recs, reasons) in found.items()]
    return sorted(results, key=lambda c: (-c.tier, c.test))


def rank_with_sie(candidates: list[Candidate], query: str, *, endpoint: str, model: str) -> tuple[list[Candidate], dict[str, Any]]:
    """Score supported candidates locally and preserve a visible deterministic fallback."""
    target = urlsplit(endpoint)
    if (target.scheme not in {"http", "https"} or target.hostname not in {"localhost", "127.0.0.1", "::1"}
            or target.username or target.password or target.path not in ("", "/") or target.query or target.fragment):
        raise ValueError("only local loopback SIE endpoints are supported; refusing to send source/CI data externally")
    if len({c.test for c in candidates}) != len(candidates):
        raise ValueError("SIE candidates must have unique supported test selectors")
    if len(candidates) <= 1:
        return candidates, {"used": False, "calls": 0, "fallback": False, "reason": "not enough eligible candidates"}
    submitted = candidates[:24]
    entries = [
        {"id": "TEST-" + hashlib.sha256(c.test.encode()).hexdigest()[:24], "test": c.test, "tier": c.tier,
         "record_ids": [r.id for r in c.records],
         "text": ("test=" + c.test + "\n" + "; ".join(r.summary for r in c.records))[:1500]}
        for c in submitted
    ]
    info = {"used": False, "calls": 0, "fallback": False, "model": model, "endpoint": endpoint,
            "input_count": len(entries), "not_scored": len(candidates) - len(entries),
            "query": query[:3000], "input_candidates": entries, "http_attempts": []}
    started = perf_counter_ns()
    try:
        from importlib.metadata import version
        from httpx import Client, HTTPError
        from sie_sdk import SIEClient, SIEError
        from sie_sdk.types import Item
    except ImportError:
        info.update(fallback=True, reason="sie_dependencies_unavailable",
                    duration_ms=(perf_counter_ns() - started) / 1e6)
        return candidates, info

    def request_started(request):
        request.extensions["citriage_started_ns"] = perf_counter_ns()

    def response_received(response):
        if response.request.url.path.startswith("/v1/score/"):
            info["http_attempts"].append({
                "status": response.status_code,
                "latency_ms": (perf_counter_ns() - response.request.extensions["citriage_started_ns"]) / 1e6,
                "authorization_present": "authorization" in response.request.headers,
                "remote_forbidden": response.request.headers.get("X-SIE-Remote") == "forbid",
                "request_sha256": hashlib.sha256(response.request.content).hexdigest(),
            })

    info["sdk_version"] = version("sie-sdk")
    try:
        with Client(base_url=endpoint, trust_env=False, follow_redirects=False, timeout=5.0,
                    event_hooks={"request": [request_started], "response": [response_received]}) as transport:
            with SIEClient(endpoint, remote="forbid", api_key="", http_client=transport) as client:
                items = [Item(id=row["id"], text=row["text"]) for row in entries]
                score_started = perf_counter_ns()
                result = client.score(model, query=Item(text=info["query"]), items=items,
                                      wait_for_capacity=False, provision_timeout_s=30, max_oom_retries=0)
                info["score_duration_ms"] = (perf_counter_ns() - score_started) / 1e6
        expected = {row["id"] for row in entries}
        scores = {}
        for row in result["scores"]:
            item_id, score = row["item_id"], row["score"]
            if (item_id not in expected or item_id in scores or isinstance(score, bool)
                    or not isinstance(score, (int, float)) or not math.isfinite(score)):
                raise ValueError("invalid score or candidate identity")
            scores[item_id] = score
        if scores.keys() != expected or result.get("model", model) != model:
            raise ValueError("missing score or model mismatch")
    except (SIEError, HTTPError) as error:
        reason = "invalid_sie_response" if getattr(error, "status_code", None) == 200 else "sie_unavailable"
        info.update(fallback=True, reason=reason, error_type=type(error).__name__,
                    duration_ms=(perf_counter_ns() - started) / 1e6)
        return candidates, info
    except (KeyError, TypeError, ValueError) as error:
        info.update(fallback=True, reason="invalid_sie_response", error_type=type(error).__name__,
                    duration_ms=(perf_counter_ns() - started) / 1e6)
        return candidates, info
    # Validation tiers cannot be overturned by semantic similarity.
    ordering = sorted(range(len(submitted)), key=lambda i: (-submitted[i].tier, -scores[entries[i]["id"]], submitted[i].test))
    ranked = [submitted[i] for i in ordering] + candidates[24:]
    info.update(used=True, calls=1, duration_ms=(perf_counter_ns() - started) / 1e6,
                service_order=[row["item_id"] for row in result["scores"]],
                output_tests=[c.test for c in ranked],
                response={"model": result.get("model", model), "scores": result["scores"]})
    return ranked, info


def classify_failure_groups(failures: list[Failure]) -> list[dict[str, Any]]:
    """Group only by an explicitly observed exception class, never inferred root cause."""
    groups: dict[str, list[str]] = {}
    for failure in failures:
        match = EXCEPTION.search(failure.message)
        key = match.group(1) if match else "unclassified"
        groups.setdefault(key, []).append(failure.selector)
    return [{"exception_type": key, "tests": sorted(tests), "count": len(tests),
             "interpretation": "Shared exception class, not proof of a shared root cause"}
            for key, tests in sorted(groups.items())]


def build_report(log: str, history: list[Record], *, mode: str = "fixture", sie_endpoint: str = "http://127.0.0.1:18080",
                 model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2", max_tests: int = 3, ci_time: str | None = None,
                 source_format: str = "pytest-log", ci_only: bool = True) -> dict[str, Any]:
    failures = parse_junit_xml(log) if source_format == "junit-xml" else parse_ci_log(log)
    if ci_time:
        cutoff = _parsed_timestamp(ci_time)
        history = [r for r in history if _parsed_timestamp(r.timestamp) < cutoff]
    trace_paths = parse_trace_paths(log)
    current = current_ci_records(failures, log, source_format=source_format, ci_time=ci_time) if ci_only else []
    # Global traceback paths in multi-failure logs are not attributable to an
    # individual failed selector; using them to expand candidates would create
    # unjustified cross-failure relationships.
    candidates = find_candidates(failures, history + current, trace_paths if len(failures) <= 1 else [])
    # Historical support is distinct from the explicit current-CI failure itself.
    historically_supported = [c.test for c in candidates if any(r.evidence_kind == "historical" for r in c.records)]
    sie = {"used": False, "calls": 0, "fallback": False,
           "reason": "fixture_mode" if mode == "fixture" else "no_supported_candidates"}
    if mode == "sie" and candidates:
        query = "\n".join(f"{failure.selector}: {failure.message}" for failure in failures)
        candidates, sie = rank_with_sie(candidates, query, endpoint=sie_endpoint, model=model)
    report: dict[str, Any] = {
        "schema_version": "1.1", "status": "candidates" if candidates else "insufficient_evidence",
        "source_format": source_format, "source_sha256": hashlib.sha256(log.encode("utf-8")).hexdigest(),
        "ci_failures": [dataclasses.asdict(f) for f in failures],
        "failure_groups": classify_failure_groups(failures),
        "ci_trace_paths": [{"path": p, "line": n} for p, n in trace_paths],
        "chronology": {"ci_time": ci_time, "checked": bool(ci_time)},
        "evidence": {"current_ci_failing_selectors": len(current),
                     "historically_supported_tests": len(historically_supported),
                     "historically_supported_selectors": historically_supported},
        "recommendations": [
            {"test": c.test, "evidence_tier": c.tier, "reasons": list(c.reasons),
             "records": [dataclasses.asdict(r) for r in c.records]}
            for c in candidates[:max_tests]],
        "candidate_tests": [c.test for c in candidates],
        "uncovered_ci_failures": [f.selector for f in failures if all(c.test != f.selector for c in candidates)],
        "unexplained_trace_paths": [p for p, _ in trace_paths if not any(
            p == s or p.endswith("/" + s) for r in history for s in r.paths)],
        "sie": sie, "execution": {"status": "not_requested"},
        "audit": [{"action": "parse_ci", "found_failures": len(failures)},
                  {"action": "evidence_lookup", "eligible_candidates": len(candidates)},
                  {"action": "sie_rerank", **sie}],
    }
    if not candidates:
        report["reason"] = "No supported test selector found in current CI or historical evidence"
    elif current and not historically_supported:
        report["limitations"] = ["Recommendations rely only on explicit failures in this CI observation; root cause and historical relevance are unverified."]
    return report


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
