"""Offline replay of pinned CI observations. This module never executes project code."""
from __future__ import annotations

import hashlib
import json
import re
import statistics
import time
from pathlib import Path
from typing import Any

from .core import build_report, read_history, valid_selector

HASH = re.compile(r"^[0-9a-f]{64}$")
SHA = re.compile(r"^[0-9a-f]{40}$")


def _artifact(base: Path, descriptor: dict[str, Any], *, max_size: int) -> str:
    if not isinstance(descriptor, dict):
        raise ValueError("artifact must contain relative path and sha256")
    name, expected = descriptor.get("path"), descriptor.get("sha256")
    if not isinstance(name, str) or not name or not isinstance(expected, str) or not HASH.fullmatch(expected):
        raise ValueError("artifact must contain relative path and 64-character sha256")
    file = base / name
    if file.is_symlink() or not file.is_file() or not file.resolve().is_relative_to(base.resolve()):
        raise ValueError(f"artifact path missing or unsafe: {name}")
    if file.stat().st_size > max_size:
        raise ValueError(f"artifact size limit exceeded: {name}")
    raw = file.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"artifact digest mismatch: {name}")
    return raw.decode("utf-8")


def percentile(values: list[float], percent: int) -> float:
    if not values:
        return 0.0
    vals = sorted(values)
    index = (len(vals) - 1) * percent / 100
    lower = int(index)
    upper = min(len(vals) - 1, lower + 1)
    return vals[lower] + (vals[upper] - vals[lower]) * (index - lower)


def benchmark(manifest: Path, *, mode: str = "fixture", sie_url: str = "http://127.0.0.1:18080") -> dict[str, Any]:
    """Score pinned observations without passing ground truth to the ranker."""
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != "1" or not isinstance(data.get("cases"), list):
        raise ValueError("benchmark manifest needs schema_version 1 and cases array")
    if not 1 <= len(data["cases"]) <= 100:
        raise ValueError("benchmark must have between 1 and 100 cases")
    base = manifest.parent
    cases = []
    elapsed = []
    seen = set()
    for entry in data["cases"]:
        if not isinstance(entry, dict):
            raise ValueError("case must be an object")
        case_id = entry.get("id")
        if not isinstance(case_id, str) or not case_id or case_id in seen:
            raise ValueError("case IDs must be nonempty and unique")
        seen.add(case_id)
        origin = entry.get("origin")
        if origin not in {"controlled", "public_ci", "private_ci"}:
            raise ValueError("case origin must be controlled, public_ci, or private_ci")
        kind = entry.get("source_format", "pytest-log")
        if kind not in {"pytest-log", "junit-xml"}:
            raise ValueError("unknown CI artifact format")
        actual = entry.get("expected_failing_tests", [])
        if not isinstance(actual, list) or not all(isinstance(x, str) and valid_selector(x) for x in actual):
            raise ValueError("expected_failing_tests requires valid selectors")
        sha = entry.get("checkout_sha")
        if origin != "controlled" and (not isinstance(sha, str) or not SHA.fullmatch(sha)):
            raise ValueError("real CI case must include 40-character checkout SHA")
        log = _artifact(base, entry.get("ci_artifact"), max_size=4 * 1024 * 1024)
        history = []
        if entry.get("history_artifact"):
            hist_payload = _artifact(base, entry["history_artifact"], max_size=8 * 1024 * 1024)
            # read_history verifies schema and timestamps, so keep one source of truth.
            import tempfile
            with tempfile.TemporaryDirectory(prefix="citriage-hist-") as temp:
                path = Path(temp) / "history.json"
                path.write_text(hist_payload, encoding="utf-8")
                history = read_history(path)
        start = time.perf_counter_ns()
        result = build_report(log, history, mode=mode, sie_endpoint=sie_url,
                              ci_time=entry.get("ci_time"), source_format=kind,
                              ci_only=entry.get("allow_current_ci", True))
        elapsed_ms = (time.perf_counter_ns() - start) / 1e6
        elapsed.append(elapsed_ms)
        picks = [r["test"] for r in result["recommendations"]]
        cases.append({
            "id": case_id, "origin": origin, "checkout_sha": sha,
            "ci_artifact_sha256": result["source_sha256"],
            "expected_failing_tests": actual, "predicted_tests": picks,
            "top1_hit": bool(actual and picks and picks[0] in actual),
            "top3_hit": bool(actual and set(picks) & set(actual)),
            "abstained": len(picks) == 0, "sie_model_called": result["sie"].get("used", False),
            "sie": result["sie"], "elapsed_ms": round(elapsed_ms, 3),
            "chronology_checked": result["chronology"]["checked"],
            "candidate_evidence": result["evidence"],
        })
    regression = [c for c in cases if c["expected_failing_tests"]]
    return {
        "schema_version": "1", "mode": mode,
        "case_count": len(cases), "regression_cases": len(regression),
        "top1_hits": sum(c["top1_hit"] for c in regression),
        "top3_hits": sum(c["top3_hit"] for c in regression),
        "abstentions": sum(c["abstained"] for c in cases),
        "sie_calls": sum(int(c["sie_model_called"]) for c in cases),
        "median_ms": round(statistics.median(elapsed), 3),
        "p95_ms": round(percentile(elapsed, 95), 3),
        "origin_counts": {key: sum(c["origin"] == key for c in cases) for key in ("controlled", "public_ci", "private_ci")},
        "cases": cases,
        "caveat": "Replay of saved evidence; does not execute tests or independently authenticate upstream CI URLs.",
    }
