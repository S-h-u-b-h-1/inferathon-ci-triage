"""Read-only capture of authentic GitHub Actions CI evidence.

Never executes downloaded content, never dispatches workflows, and never changes
repositories. External provenance is checked against GitHub's live run/job APIs.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timedelta
import urllib.error
import urllib.request
from urllib.parse import urlsplit
from pathlib import Path
from typing import Any

from .core import ANSI, GITHUB_LINE_PREFIX, parse_ci_log, sha256_file

REPO_NAME = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
COMMIT = re.compile(r"^[a-fA-F0-9]{40}$")
MAX_JSON = 2 * 1024 * 1024
MAX_LOG = 4 * 1024 * 1024


def checkout_from_log(text: str) -> dict[str, Any]:
    """Require a full SHA printed by the checkout action's explicit Git command."""
    lines = [GITHUB_LINE_PREFIX.sub("", ANSI.sub("", line.strip().lstrip("\ufeff")))
             for line in text.splitlines()]
    proofs = []
    for number, line in enumerate(lines[:-1]):
        if re.fullmatch(r"\[command\].*\bgit log -1 --format=%H", line):
            if COMMIT.fullmatch(lines[number + 1]):
                proofs.append({"sha": lines[number + 1].lower(), "command_line": number + 1,
                               "sha_line": number + 2})
    if not proofs or len({proof["sha"] for proof in proofs}) != 1:
        raise ValueError("checkout SHA is missing or ambiguous in the original job log")
    return proofs[0]


def verify_checkout_step(text: str, proof: dict, job: dict) -> None:
    """Bind the printed SHA to the checkout step's authenticated API timestamps."""
    line = text.splitlines()[proof["sha_line"] - 1].lstrip("\ufeff")
    timestamp = line.partition(" ")[0]
    observed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    for step in job.get("steps", []):
        if not step["name"].startswith("Run actions/checkout@") or step["conclusion"] != "success":
            continue
        start = datetime.fromisoformat(step["started_at"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(step["completed_at"].replace("Z", "+00:00")) + timedelta(seconds=1)
        if start <= observed < end:
            return
    raise ValueError("logged SHA falls outside the successful checkout step")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Keep API bearer tokens out of externally hosted Actions log archives."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("non-HTTPS redirect refused")
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected and urlsplit(req.full_url).netloc != urlsplit(newurl).netloc:
            redirected.remove_header("Authorization")
            # Keep the original GitHub token off all cross-origin requests.
            redirected.unredirected_hdrs.pop("Authorization", None)
        return redirected


def _read_url(url: str, *, token: str | None, max_size: int) -> bytes:
    if not url.startswith("https://api.github.com/"):
        raise ValueError("only GitHub REST HTTPS URLs are accepted")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "citriage-evidence-capture/0.2",
               "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    opener = urllib.request.build_opener(_SafeRedirect())
    try:
        with opener.open(request, timeout=25) as response:
            if not response.geturl().startswith("https://"):
                raise ValueError("GitHub redirected to a non-HTTPS URL")
            body = response.read(max_size + 1)
            if len(body) > max_size:
                raise ValueError("CI response exceeds byte limit")
            return body
    except urllib.error.HTTPError as exc:
        if exc.code == 410:
            raise ValueError("GitHub archived log unavailable (HTTP 410); try another recent job or existing JUnit artifact") from exc
        raise ValueError(f"GitHub API returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise ValueError(f"GitHub API connection failed: {exc.reason}") from exc


def _read_json(url: str, *, token: str | None) -> dict[str, Any]:
    obj = json.loads(_read_url(url, token=token, max_size=MAX_JSON))
    if not isinstance(obj, dict):
        raise ValueError("expected a JSON object from GitHub API")
    return obj


def capture_job(repo: str, run_id: int, job_id: int, dest: Path, *, token: str | None = None) -> dict[str, Any]:
    """Capture a failed job with its run-head SHA and an immutable log hash.

    GitHub's run.head_sha does not by itself prove what actions/checkout
    actually checked out (especially for pull_request merge refs).
    """
    if not REPO_NAME.fullmatch(repo) or repo.startswith(".") or "/." in repo or run_id < 1 or job_id < 1:
        raise ValueError("invalid GitHub owner/repo, run, or job identifier")
    if dest.exists():
        raise FileExistsError(f"case directory already exists: {dest}")
    api = f"https://api.github.com/repos/{repo}/actions"
    run = _read_json(f"{api}/runs/{run_id}", token=token)
    job = _read_json(f"{api}/jobs/{job_id}", token=token)
    sha = run.get("head_sha")
    if not isinstance(sha, str) or not COMMIT.fullmatch(sha):
        raise ValueError("GitHub run has no immutable 40-character checkout SHA")
    if job.get("run_id") != run_id or job.get("id") != job_id:
        raise ValueError("job ID is not from the selected workflow run")
    if run.get("status") != "completed" or job.get("conclusion") != "failure":
        raise ValueError("selected job is not a completed failing GitHub Actions job")
    raw_log = _read_url(f"{api}/jobs/{job_id}/logs", token=token, max_size=MAX_LOG)
    text = raw_log.decode("utf-8-sig")
    failures = parse_ci_log(text)
    try:
        checkout = checkout_from_log(text)
        verify_checkout_step(text, checkout, job)
    except ValueError:
        checkout = None
    commit = None
    if checkout:
        commit = _read_json(f"https://api.github.com/repos/{repo}/commits/{checkout['sha']}", token=token)
        if commit.get("sha") != checkout["sha"]:
            raise ValueError("GitHub commit identity differs from the log's checkout SHA")
    stamp = job.get("completed_at") or run.get("updated_at")
    if not isinstance(stamp, str) or not stamp:
        raise ValueError("GitHub job does not expose a completion timestamp")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="citriage-harvest-", dir=dest.parent) as tmp:
        out = Path(tmp)
        (out / "job.log").write_bytes(raw_log)
        for name, metadata in (("run", run), ("job", job), ("commit", commit)):
            if metadata is not None:
                (out / f"{name}.json").write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        digest = sha256_file(out / "job.log")
        receipt = {
            "schema_version": "1",
            "source": "GitHub Actions REST API", "repo": repo, "run_id": run_id, "job_id": job_id,
            "run_head_sha": sha, "checkout_sha_verified": checkout is not None,
            "checkout_sha": checkout["sha"] if checkout else None, "checkout_proof": checkout,
            "run_url": run.get("html_url"), "job_url": job.get("html_url"),
            "run_conclusion": run.get("conclusion"), "job_conclusion": job.get("conclusion"),
            "run_attempt": run.get("run_attempt"), "workflow_name": run.get("name"),
            "job_name": job.get("name"), "runner_name": job.get("runner_name"),
            "runner_labels": job.get("labels"), "completed_at": stamp,
            "log_sha256": digest, "log_bytes": len(raw_log),
            "explicit_pytest_failures": [f.selector for f in failures],
            "verification": {
                "github_metadata_checked": True,
                "log_checksum_saved": True,
                "exact_checkout_test_replay": False,
                "limitation": "No local reproduction occurred. The checkout SHA requires an explicit logged Git command and matching GitHub commit metadata.",
            },
        }
        (out / "provenance.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
        case = {
            "id": f"github-{repo.replace('/', '-')}-{run_id}-{job_id}",
            "origin": "public_ci", "source_format": "pytest-log",
            "run_head_sha": sha, "checkout_sha": checkout["sha"] if checkout else None,
            "ci_time": stamp, "ci_artifact": {"path": "job.log", "sha256": digest},
            "expected_failing_tests": [f.selector for f in failures],
            "upstream_run_url": run.get("html_url"),
            "note": "Environment and independent reproduction still require verification. Expected selectors are explicit in CI.",
        }
        (out / "benchmark-case.json").write_text(json.dumps(case, indent=2, sort_keys=True) + "\n")
        out.rename(dest)
    return receipt
