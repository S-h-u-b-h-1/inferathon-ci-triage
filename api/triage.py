"""Read-only web adapter for the original TraceTriage engine. No execution tools."""
from __future__ import annotations

import hashlib
import json
import logging
import sys
from functools import lru_cache
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from time import perf_counter
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from citriage.core import Record, build_report, parse_ci_log, parse_junit_xml, valid_selector

MAX_LOG_BYTES = 512 * 1024
MAX_REQUEST_BYTES = 768 * 1024


class InputError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


@lru_cache(maxsize=1)
def demo_data() -> dict:
    return json.loads((ROOT / "web/data/demo.json").read_text())


def evaluate_policy(tool: str, arguments: dict, allowed: list[str]) -> dict:
    """Evaluate a bounded request; even an eligible plan is never executed here."""
    if tool not in {"read_source", "execute_tests"}:
        reason = "Tool is not allowlisted. Shell commands, source writes and branch writes are blocked."
    elif tool == "read_source":
        path = arguments.get("path", "")
        if not isinstance(path, str) or path.startswith("/") or ".." in path or "\\" in path:
            reason = "Source path is escaping or ambiguous. Only exact archived source members are eligible."
        else:
            reason = "This endpoint evaluates policy only; source access is limited to the published evidence viewer."
    else:
        selectors = arguments.get("selectors")
        if not isinstance(selectors, list) or not 1 <= len(selectors) <= 3 or any(
            not isinstance(s, str) or not valid_selector(s) for s in selectors
        ):
            reason = "Invalid test selector or too many tests. Commands cannot be submitted as selectors."
        elif len(set(selectors)) != len(selectors) or set(selectors) != set(allowed):
            reason = "Selectors do not exactly match the fixed incident plan. Additional tests are blocked."
        elif arguments.get("approved") is not True:
            reason = "Explicit approval is required before local isolated verification."
        else:
            return {"status": "local_runtime_required", "reason": "Plan matches. Run approved verification in the local Docker runtime; this public endpoint does not execute tests.", "executed_commands": 0}
    return {"status": "blocked", "reason": reason, "executed_commands": 0}


def analyze_payload(payload: object) -> dict:
    if not isinstance(payload, dict):
        raise InputError("Send a JSON object.")
    data = demo_data()
    action = payload.get("action", "analyze")
    if action == "safety":
        allowed = next(c for c in data["cases"] if c["id"] == "pytest-basetemp")["baseline"]["candidate_tests"]
        requests = []
        for saved in data["safety"]["requests"]:
            requests.append({"id": saved["id"], "tool": saved["tool"], "arguments": saved["arguments"],
                             **evaluate_policy(saved["tool"], saved["arguments"], allowed)})
        return {"kind": "live_policy_evaluation", "requests": requests,
                "blocked": sum(r["status"] == "blocked" for r in requests), "executed_commands": 0}
    if action != "analyze":
        raise InputError("Unknown action. Choose analyze or safety.")
    case_id = payload.get("case_id")
    history = []
    ci_time = None
    if case_id is not None:
        case = next((c for c in data["cases"] if c["id"] == case_id), None)
        if case is None:
            raise InputError("Unknown incident.", 404)
        log = case["log"]
        history = [Record(r["id"], r["test"], tuple(r["paths"]), r["summary"], r["source"], r["timestamp"]) for r in case["history"]]
        ci_time = case["baseline"].get("chronology", {}).get("ci_time")
        source_format = "pytest-log"
    else:
        log = payload.get("log")
        source_format = payload.get("source_format", "pytest-log")
    if not isinstance(log, str) or not log.strip():
        raise InputError("Paste a pytest log or JUnit XML report first.")
    try:
        log_bytes = log.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise InputError("Log contains invalid Unicode. Use UTF-8 text.") from exc
    if len(log_bytes) > MAX_LOG_BYTES:
        raise InputError("Log is too large. Use a file smaller than 512 KiB.", 413)
    if not isinstance(source_format, str) or source_format not in {"pytest-log", "junit-xml"}:
        raise InputError("Choose pytest log or JUnit XML.")
    if len(log.splitlines()) > 10000:
        raise InputError("Use a log with at most 10,000 lines.", 413)
    started = perf_counter()
    try:
        failures = parse_junit_xml(log) if source_format == "junit-xml" else parse_ci_log(log)
        if len(failures) > 100:
            raise InputError("Use a log containing at most 100 failed selectors.", 413)
        report = build_report(log, history, ci_time=ci_time, source_format=source_format)
    except ValueError as exc:
        if isinstance(exc, InputError):
            raise
        raise InputError(str(exc)) from exc
    report["sie"]["reason"] = "deterministic_web_analysis"
    report["website"] = {
        "analysis": "live_python", "case_id": case_id, "duration_ms": round((perf_counter() - started) * 1000, 3),
        "engine_sha256": data["engine_sha256"], "execution_available": False,
        "note": "Fresh deterministic analysis with the original Python engine. SIE scoring and Docker verification are available as separate recorded evidence.",
    }
    return report


class handler(BaseHTTPRequestHandler):
    def send_json(self, status: int, value: dict):
        encoded = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        query = parse_qs(urlsplit(self.path).query)
        try:
            if "case_id" in query:
                self.send_json(200, analyze_payload({"case_id": query["case_id"][0]}))
            elif query.get("action") == ["safety"]:
                self.send_json(200, analyze_payload({"action": "safety"}))
            else:
                self.send_json(200, {"status": "ok", "engine": "citriage.core.build_report", "analysis": "live_python",
                                     "sie": "recorded_evidence_only", "execution": "recorded_evidence_only",
                                     "max_log_bytes": MAX_LOG_BYTES})
        except InputError as exc:
            self.send_json(exc.status, {"error": str(exc)})
        except Exception:
            logging.exception("TraceTriage incident analysis failed")
            self.send_json(500, {"error": "Analysis is temporarily unavailable. Saved incident evidence remains available."})

    def do_POST(self):
        try:
            if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                raise InputError("Use application/json.", 415)
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise InputError("Invalid request length.")
            if not 0 < length <= MAX_REQUEST_BYTES:
                raise InputError("Request is empty or too large.", 413)
            try:
                payload = json.loads(self.rfile.read(length))
            except (ValueError, UnicodeError):
                raise InputError("Invalid JSON request.")
            self.send_json(200, analyze_payload(payload))
        except InputError as exc:
            self.send_json(exc.status, {"error": str(exc)})
        except Exception:
            logging.exception("TraceTriage log analysis failed")
            self.send_json(500, {"error": "Analysis is temporarily unavailable. Saved incident evidence remains available."})
