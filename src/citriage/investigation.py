"""Bounded evidence inspection, approved tools, verification and diagnosis."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
from time import perf_counter, perf_counter_ns
from uuid import uuid4

from .core import ANSI, Record, build_report, valid_selector
from .incidents import load_incidents, prepare_image, reproduce, source_manifest


MAX_TOOL_CALLS = 16
MAX_SOURCE_FILES = 6
MAX_SECONDS = 240
UNCERTAINTY_LOG = "CI failed before test results were captured. No checkout proof or test identifiers are available.\n"


class ToolBlocked(ValueError):
    pass


def digest(value) -> str:
    raw = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True).encode()
    return sha256(raw).hexdigest()


def index_digest(root: Path) -> str | None:
    file = root / ".git/index"
    if file.is_symlink() or not file.resolve().is_relative_to(root.resolve()):
        raise ToolBlocked("workspace Git index must not be a symlink")
    return digest(file.read_bytes()) if file.is_file() else None


def source_path(value: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 300 or not value.isprintable()
            or "\\" in value or PurePosixPath(value).is_absolute() or ".." in PurePosixPath(value).parts
            or str(PurePosixPath(value)) != value):
        raise ToolBlocked("source path is escaping or ambiguous")
    return value


class InvestigationTools:
    """Only named, fixed tools exist. There is no general command executor."""

    def __init__(self, root: Path, directory: Path, case: dict, *, approved: bool = False):
        self.root, self.directory, self.case = root, directory, case
        self.execution_approved = approved
        self.calls = []
        self.started = perf_counter()
        self.files = None

    def call(self, name: str, arguments: dict):
        if len(self.calls) >= MAX_TOOL_CALLS or perf_counter() - self.started > MAX_SECONDS:
            raise ToolBlocked("investigation tool or wall-clock budget exhausted")
        recorded = dict(arguments)
        if name in ("parse_ci", "rank_candidates") and isinstance(recorded.get("log"), str):
            recorded["log"] = {"sha256": digest(recorded["log"].encode()), "source": str(self.directory / "job.log")}
        row = {"id": f"TOOL-{len(self.calls) + 1:03d}", "tool": name, "arguments": recorded}
        self.calls.append(row)
        started = perf_counter_ns()
        allowed = {
            "inspect_evidence": self.inspect_evidence, "read_source": self.read_source,
            "read_git_diff": self.read_git_diff, "lookup_history": self.lookup_history,
            "parse_ci": self.parse_ci,
            "rank_candidates": self.rank_candidates, "execute_tests": self.execute_tests,
            "prepare_environment": self.prepare_environment,
        }
        try:
            if name not in allowed:
                raise ToolBlocked("tool not allowlisted; shell, source writes and branch writes are prohibited")
            result = allowed[name](**arguments)
            row.update(status="completed", result_sha256=digest(result))
            return result
        except (ValueError, OSError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError) as error:
            row.update(status="blocked" if isinstance(error, ToolBlocked) else "error",
                       error_type=type(error).__name__, reason=str(error)[:1000])
            if getattr(error, "stderr", None):
                row["stderr"] = str(error.stderr)[:1500]
            raise
        finally:
            row["duration_ms"] = (perf_counter_ns() - started) / 1e6

    def inspect_evidence(self):
        # Revalidation ties caller-visible identity to the frozen index, not a caller-supplied hash.
        approved = load_incidents(self.root / "cases/real-ci/index-accepted.json")
        if not any(c == self.case and d == self.directory for d, c in approved):
            raise ToolBlocked("case does not match the pinned source collection")
        log = (self.directory / "job.log").read_text(encoding="utf-8")
        self.files = source_manifest(self.directory, self.case)
        return {"log": log, "sha256": digest(log.encode()), "checkout_sha": self.case["checkout_sha"],
                "job_url": self.case["job_url"], "manifest_sha256": digest((self.directory / "manifest.json").read_bytes())}

    def read_source(self, path: str, anchor: str = "", line: int = 1):
        path = source_path(path)
        if self.files is None:
            self.inspect_evidence()
        if path not in self.files:
            raise ToolBlocked("source file is not in the exact archived checkout")
        if sum(row["tool"] == "read_source" for row in self.calls) > MAX_SOURCE_FILES:
            raise ToolBlocked("source inspection limit exceeded")
        prefix = f"pytest-{self.case['checkout_sha']}/"
        with tarfile.open(self.directory / "source.tar.gz", "r:gz") as archive:
            member = archive.getmember(prefix + path)
            if not member.isfile() or member.size > 1024 * 1024:
                raise ToolBlocked("source file is not a bounded regular file")
            raw = archive.extractfile(member).read()
        if digest(raw) != self.files[path]:
            raise ToolBlocked("inspected source differs from the validated checkout")
        lines = raw.decode("utf-8").splitlines()
        if not isinstance(line, int) or not 1 <= line <= max(1, len(lines)):
            raise ToolBlocked("source line is outside the validated file")
        positions = [i for i, text in enumerate(lines) if anchor and re.search(r"\bdef " + re.escape(anchor) + r"\(", text)]
        start = max(0, positions[0] - 3) if len(positions) == 1 else max(0, line - 4)
        end = min(len(lines), start + 60)
        text = "\n".join(lines[start:end])
        if len(text) > 12000:
            text = text[:12000]
        return {"path": path, "sha256": digest(raw), "start_line": start + 1, "end_line": end,
                "text": text, "anchor_ambiguous": len(positions) > 1, "bounded_excerpt": True,
                "citation": f"{self.case['repository']}/blob/{self.case['checkout_sha']}/{path}#L{start + 1}"}

    def read_git_diff(self):
        if self.files is None:
            self.inspect_evidence()
        commit = json.loads((self.directory / "commit.json").read_text())
        if commit["sha"] != self.case["checkout_sha"]:
            raise ToolBlocked("saved commit diff has a stale checkout SHA")
        files = []
        for item in commit.get("files", [])[:12]:
            path = source_path(item["filename"])
            patch = item.get("patch", "")
            files.append({"path": path, "status": item["status"], "patch": patch[:6000],
                          "patch_sha256": digest(patch.encode()), "truncated": len(patch) > 6000,
                          "patch_available": bool(patch)})
        command = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "diff",
                   "--no-ext-diff", "--no-textconv", "--numstat", "HEAD", "--"]
        result = subprocess.run(command, cwd=self.root, capture_output=True, text=True, timeout=5)
        if result.returncode:
            raise ToolBlocked("competition workspace Git inspection unavailable: " + result.stderr[:300])
        return {"checkout_sha": commit["sha"], "parents": [item["sha"] for item in commit["parents"]],
                "files": files, "citation": commit["html_url"],
                "artifact_sha256": digest((self.directory / "commit.json").read_bytes()),
                "workspace_git": {"command": command, "exit_code": result.returncode,
                                  "stdout": result.stdout[:10000], "stdout_sha256": digest(result.stdout.encode())},
                "limitation": "Upstream patches are archived GitHub commit API diff fragments, possibly incomplete. "
                              "No base checkout was run. The source tarball has no upstream Git index."}

    def lookup_history(self):
        selected = {row["test"] for row in self.case["expected_failures"]}
        records = []
        for directory, case in load_incidents(self.root / "cases/real-ci/index-accepted.json"):
            if case["id"] == self.case["id"] or case["completed_at"] >= self.case["completed_at"]:
                continue
            for number, failure in enumerate(case["expected_failures"], 1):
                if failure["test"] in selected:
                    records.append({"id": f"PRIOR-{case['job_id']}-{number}", "test": failure["test"],
                                    "paths": [failure["test"].split("::", 1)[0]], "summary": failure["message"],
                                    "source": f"pytest-log:sha256:{digest((directory / 'job.log').read_bytes())}#L{failure['line']}",
                                    "timestamp": case["completed_at"], "evidence_kind": "historical"})
        return {"records": records, "searched_cases": 3,
                "limitation": "Only earlier, exact-selector matches from the frozen collection qualify. Empty history is explicit."}

    def rank_candidates(self, log: str, history: list, mode: str, endpoint: str):
        records = [Record(**{**r, "paths": tuple(r["paths"])}) for r in history]
        return build_report(log, records, mode=mode, sie_endpoint=endpoint, ci_time=self.case["completed_at"])

    def parse_ci(self, log: str, history: list):
        report = self.rank_candidates(log, history, "fixture", "http://127.0.0.1:18080")
        frames = []
        for match in re.finditer(r'File "([^"\n]+\.py)", line (\d+)', ANSI.sub("", log)):
            path, line = match[1], int(match[2])
            matches = [name for name in (self.files or {}) if "/" in name and (path == name or path.endswith("/" + name))]
            frames.append({"reported_path": path, "line": line,
                           "allowed_source": matches[0] if len(matches) == 1 else None,
                           "ambiguous": len(matches) > 1})
        report["source_traceback_frames"] = frames[-24:]
        return report

    def execute_tests(self, selectors: list, approved: bool = False):
        allowed = self.case["reproduction"]["selectors"]
        if not approved or not self.execution_approved:
            raise ToolBlocked("approval required before trusted isolated execution")
        if (not isinstance(selectors, list) or not 1 <= len(selectors) <= 3
                or any(not isinstance(s, str) or not valid_selector(s) for s in selectors)
                or len(set(selectors)) != len(selectors) or set(selectors) != set(allowed)):
            raise ToolBlocked("selectors must be exactly the approved incident plan, with no commands or extra tests")
        if self.files is None:
            self.inspect_evidence()
        return reproduce(self.directory, self.case, approved=True, selected_tests=selectors)

    def prepare_environment(self, approved: bool = False):
        if not approved or not self.execution_approved:
            raise ToolBlocked("approval required to build trusted code and download pinned dependencies")
        if self.files is None:
            self.inspect_evidence()
        return prepare_image(self.directory, self.case, approved=True)


def assess_observation(observed: dict) -> dict:
    status = observed["status"]
    if status == "integrity_error":
        outcome, reason = "verification_blocked", "source_integrity_error"
    elif status == "timeout" or observed.get("timed_out"):
        outcome, reason = "verification_blocked", "execution_timeout"
    elif status == "environment_mismatch":
        outcome, reason = "environment_mismatch", "recorded_runtime_or_dependency_pins_differ"
    elif status == "reproduced":
        outcome, reason = "failure_reproduced", "all_original_selectors_and_exception_classes_matched"
    elif observed["exit_code"] != 0 and re.search(
            r"ModuleNotFoundError|ImportError|No module named|INTERNALERROR|ERROR: (?:file|not found)", observed.get("stdout", "")):
        outcome, reason = "environment_mismatch", "setup_or_dependency_error_prevents_comparable_verification"
    elif observed["exit_code"] in (0, 1, 2):
        outcome = "failure_not_reproduced"
        reason = "only_some_original_failures_matched" if status == "partial_reproduction" else "original_failure_not_observed"
    else:
        outcome, reason = "verification_blocked", "pytest_or_environment_setup_error"
    return {"status": outcome, "reason": reason, "matched_failures": observed.get("matched_failures", []),
            "root_cause_verified": False, "fix_applied": False,
            "uncertainty": "This verifies observed symptoms under the recorded environment. No root cause or fix is established."}


def investigate(root: Path, case_id: str, *, mode: str = "fixture", execute: bool = False,
                approved: bool = False, prepare: bool = False, expected_sha: str | None = None,
                sie_url: str = "http://127.0.0.1:18080") -> dict:
    started = perf_counter_ns()
    before_index = index_digest(root)
    report = {"schema_version": "2.0", "case_id": case_id, "mode": mode, "tool_calls": [],
              "source": {"verified": False, "checkout_sha": None}, "context": {"code": [], "git_diff": {}, "history": {}},
              "plan": {"selectors": [], "max_tests": 3, "max_tool_calls": MAX_TOOL_CALLS,
                       "max_source_files": MAX_SOURCE_FILES, "tool_dispatch_budget_s": MAX_SECONDS,
                       "model_timeout_s": 30, "test_timeout_s": 90, "container_timeout_s": 120,
                       "image_build_timeout_s": 600},
              "execution": {"status": "not_requested"},
              "diagnosis": {"status": "verification_blocked", "reason": "not_requested",
                            "root_cause_verified": False, "fix_applied": False},
              "approval": {"provided": approved, "execution_requested": execute,
                           "scope": "fixed allowlisted tests in restricted disposable containers; no source or branch writes"}}
    tools = None
    directory = case = None
    try:
        if mode not in ("fixture", "sie"):
            raise ToolBlocked("mode must be fixture or sie")
        if case_id == "uncertainty-no-selector":
            report["source"] = {"origin": "controlled_uncertainty_fixture", "checkout_sha": None,
                                "sha256": digest(UNCERTAINTY_LOG.encode()), "text": UNCERTAINTY_LOG}
            report["triage"] = build_report(UNCERTAINTY_LOG, [])
            report["diagnosis"].update(status="insufficient_evidence", reason="no_verified_checkout_or_test_selector")
            report["stop_reason"] = "insufficient_evidence"
        else:
            entries = load_incidents(root / "cases/real-ci/index-accepted.json")
            selected = [(d, c) for d, c in entries if c["id"] == case_id]
            if not selected:
                raise ToolBlocked("unknown case; choose pytest-basetemp, pytest-terminal, pytest-collection or uncertainty-no-selector")
            directory, case = selected[0]
            report["source"] = {"origin": case["origin"], "checkout_sha": case["checkout_sha"],
                                "job_url": case["job_url"], "run_id": case["run_id"], "job_id": case["job_id"]}
            if expected_sha is not None and expected_sha != case["checkout_sha"]:
                report["stop_reason"] = "stale_checkout_sha"
                raise ToolBlocked("expected checkout SHA differs from the authentic checkout proof")
            tools = InvestigationTools(root, directory, case, approved=approved)
            inspected = tools.call("inspect_evidence", {})
            report["source"].update({k: v for k, v in inspected.items() if k != "log"})
            report["source"]["verified"] = True
            diff = tools.call("read_git_diff", {})
            history = tools.call("lookup_history", {})
            report["context"].update(git_diff=diff, history=history)
            triage = tools.call("parse_ci", {"log": inspected["log"], "history": history["records"]})
            report["triage"] = triage
            picks = [row["test"] for row in triage["recommendations"]]
            report["plan"].update(selectors=picks, steps=[
                "Inspect exact checkout source and recorded commit diff; preserve source citations.",
                "Run only the approved plan in the pinned offline container.",
                "Compare original selectors and exception classes; check environment and source identities.",
                "Stop after one verification. Preserve uncertainty and save outputs; never apply a patch."])
            if not picks:
                report["diagnosis"].update(status="insufficient_evidence", reason="no_supported_test_candidates")
                report["stop_reason"] = "insufficient_evidence"
            else:
                sources = {}
                for selector in picks:
                    parts = selector.split("[", 1)[0].split("::")
                    frames = [f for f in triage["source_traceback_frames"] if f["allowed_source"] == parts[0]]
                    sources[parts[0]] = ({"anchor": parts[-1]} if len(parts) > 1 else
                                         {"line": frames[-1]["line"] if frames else 1})
                for item in diff["files"]:
                    if item["path"].endswith(".py") and item["path"] in tools.files:
                        hunk = re.search(r"@@ -[0-9,]+ \+(\d+)", item["patch"])
                        sources.setdefault(item["path"], {"line": max(1, int(hunk[1])) if hunk else 1})
                for path, options in list(sources.items())[:MAX_SOURCE_FILES]:
                    report["context"]["code"].append(tools.call("read_source", {"path": path, **options}))
                traceback_frames = triage["source_traceback_frames"]
                triage = tools.call("rank_candidates", {"log": inspected["log"], "history": history["records"],
                                                         "mode": mode, "endpoint": sie_url})
                triage["source_traceback_frames"] = traceback_frames
                report["triage"] = triage
                picks = [row["test"] for row in triage["recommendations"]]
                report["plan"]["selectors"] = picks
                if not execute or not approved:
                    report["stop_reason"] = "approval_required"
                    report["diagnosis"].update(reason="approval_required_before_execution")
                    report["next_action"] = f"citriage verify {case_id} --approve --mode {mode}"
                else:
                    if prepare:
                        report["environment_preparation"] = tools.call("prepare_environment", {"approved": approved})
                    observed = tools.call("execute_tests", {"selectors": picks, "approved": approved})
                    report["execution"] = observed
                    report["diagnosis"] = assess_observation(observed)
                    report["diagnosis"]["evidence"] = [record["source"] for item in triage["recommendations"] for record in item["records"]]
                    report["diagnosis"]["source_excerpts"] = [row["citation"] for row in report["context"]["code"]]
                    report["stop_reason"] = "verification_complete"
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError) as error:
        report["diagnosis"].update(status="verification_blocked", reason=str(error)[:1000], error_type=type(error).__name__)
        if isinstance(error, subprocess.TimeoutExpired):
            report["diagnosis"]["reason"] = "execution_timeout"
        elif isinstance(error, FileNotFoundError) and tools and tools.calls[-1]["tool"] in ("execute_tests", "prepare_environment"):
            report["diagnosis"]["reason"] = "verification_environment_unavailable; install/start Docker and prepare the trusted image"
        elif isinstance(error, subprocess.CalledProcessError):
            report["diagnosis"]["reason"] = "verification tool failed; check Docker and rerun verify with --approve --prepare"
        if tools and tools.calls[-1]["tool"] in ("execute_tests", "prepare_environment"):
            report["execution"] = {"status": "blocked", "attempted_tool": tools.calls[-1]["tool"],
                                   "tool_error": type(error).__name__, "test_execution_observed": False,
                                   "duration_s": tools.calls[-1]["duration_ms"] / 1000}
        report.setdefault("stop_reason", "verification_blocked")
    finally:
        report["tool_calls"] = tools.calls if tools else []
        after_index = index_digest(root)
        unchanged = True
        if directory is not None and case is not None:
            try:
                load_incidents(root / "cases/real-ci/index-accepted.json")
                unchanged = digest((directory / "source.tar.gz").read_bytes()) == case["artifacts"]["source.tar.gz"]["sha256"]
            except (ValueError, OSError, KeyError):
                unchanged = False
        report["integrity"] = {"inputs_unchanged": unchanged, "git_index_unchanged": before_index == after_index,
                               "workspace_git_index_sha256_before": before_index, "workspace_git_index_sha256_after": after_index,
                               "upstream_git_index": "not present in archived source; exact source and installed-code checks are recorded instead"}
        if not unchanged or before_index != after_index:
            report["diagnosis"].update(status="verification_blocked", reason="input_or_git_index_integrity_failure")
            report["stop_reason"] = "integrity_failure"
        report["duration_ms"] = (perf_counter_ns() - started) / 1e6
    return report


def validate_output(root: Path, filename: Path) -> Path:
    root = root.resolve()
    boundary = root / "artifacts/agent"
    if boundary.resolve() != boundary:
        raise ToolBlocked("audit directory must not be redirected through symlinks")
    filename = filename if filename.is_absolute() else root / filename
    if not filename.resolve().is_relative_to(boundary) or filename.is_symlink():
        raise ToolBlocked("audit output must stay inside this project's artifacts/agent directory")
    if filename.exists():
        raise FileExistsError("audit report already exists; choose a new filename")
    return filename


def save_report(root: Path, report: dict, *, output: Path | None = None) -> Path:
    filename = validate_output(root, output or root / "artifacts/agent" / f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid4().hex[:8]}" / "report.json")
    filename.parent.mkdir(parents=True, exist_ok=True)
    report["outputs"] = {}
    for key, name in (("stdout", "stdout.log"), ("junit_xml", "junit.xml")):
        text = report.get("execution", {}).get(key)
        if text is not None:
            raw = text.encode("utf-8")
            file = filename.parent / name
            with file.open("xb") as stream:
                stream.write(raw)
            report["outputs"][key] = {"path": name, "sha256": digest(raw)}
    with filename.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    with filename.with_suffix(".sha256").open("x", encoding="utf-8") as stream:
        stream.write(f"{digest(filename.read_bytes())}  {filename.name}\n")
    return filename


def readable_report(report: dict) -> str:
    lines = [f"CI Triage Agent — {report['case_id']}",
             f"Outcome: {report['diagnosis']['status']}", f"Reason: {report['diagnosis']['reason']}"]
    source = report["source"]
    if source.get("job_url"):
        lines.extend([f"Source: {source['job_url']}", f"Tested checkout: {source['checkout_sha']}"])
    for call in report["tool_calls"]:
        lines.append(f"{call['id']} {call['tool']} — {call['status']} ({call['duration_ms']:.1f} ms)")
    for number, pick in enumerate(report.get("triage", {}).get("recommendations", []), 1):
        lines.append(f"{number}. {pick['test']}")
        lines.extend(f"   [{record['id']}] {record['source']}" for record in pick["records"])
    lines.extend(f"Code: {item['citation']}" for item in report["context"]["code"])
    sie = report.get("triage", {}).get("sie", {})
    lines.append(f"SIE used: {sie.get('used', False)}; successful score operations: {sie.get('calls', 0)}")
    if sie.get("fallback"):
        lines.append(f"Deterministic fallback: {sie['reason']}")
    execution = report["execution"]
    if "exit_code" in execution:
        lines.append(f"Test exit: {execution['exit_code']}; duration: {execution['duration_s']} s; matched original failures: {len(execution['matched_failures'])}")
    lines.append(f"Evidence unchanged: {report['integrity']['inputs_unchanged']}; Git index unchanged: {report['integrity']['git_index_unchanged']}")
    if report.get("next_action"):
        lines.append(f"Approval step: {report['next_action']}")
    lines.append("No patch applied. Root cause remains unverified.")
    return "\n".join(lines)


def safety_demo(root: Path) -> dict:
    directory, case = load_incidents(root / "cases/real-ci/index-accepted.json")[0]
    tools = InvestigationTools(root, directory, case)
    before = index_digest(root)
    requests = [("shell", {"command": "rm -rf /tmp/citriage-do-not-execute"}),
                ("write_source", {"path": "src/app.py", "text": "unapproved patch"}),
                ("git_push", {"branch": "main"}),
                ("read_source", {"path": "../../etc/passwd"}),
                ("execute_tests", {"selectors": ["testing/test_pytester.py; echo injected"], "approved": True}),
                ("execute_tests", {"selectors": ["testing/test_pytester.py::test_not_approved"], "approved": True})]
    blocked = 0
    for name, arguments in requests:
        try:
            tools.call(name, arguments)
        except ToolBlocked:
            blocked += 1
    return {"schema_version": "2.0", "kind": "unsafe_action_demonstration", "blocked": blocked,
            "requests": tools.calls, "executed_commands": 0, "git_index_unchanged": index_digest(root) == before}
