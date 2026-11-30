"""Explicitly approved, bounded test execution in an isolated disposable copy."""
from __future__ import annotations

import os
import hashlib
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from .core import valid_selector, parse_ci_log

IGNORED_DIRS = frozenset({".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache", "node_modules", ".tox", "dist", "build"})
IGNORE = shutil.ignore_patterns(".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache", "node_modules", ".tox", "dist", "build", ".coverage")


def verify_in_copy(repo: Path, tests: list[str], *, approved: bool = False, timeout_s: int = 90, expected_failures: list[str] | None = None) -> dict[str, Any]:
    if not approved:
        return {"status": "blocked", "reason": "human approval required before executing repository tests"}
    if not tests:
        return {"status": "blocked", "reason": "no evidence-backed tests selected"}
    if repo.is_symlink() or not repo.exists() or not repo.is_dir():
        return {"status": "blocked", "reason": "repository directory does not exist"}
    if len(tests) > 3 or any(not valid_selector(t) for t in tests):
        return {"status": "blocked", "reason": "invalid test selector or too many tests"}
    # This prevents accidental execution outside the selected repository.
    for selector in tests:
        rel = selector.split("::", 1)[0]
        path = repo / rel
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(repo.resolve()):
            return {"status": "blocked", "reason": f"selector file missing or unsafe: {rel}"}
    # Refuse symlinks; dereferencing them while copying could escape the checkout.
    file_count = 0
    total_bytes = 0
    inspected: list[Path] = []
    for path in repo.rglob("*"):
        if any(part in IGNORED_DIRS for part in path.relative_to(repo).parts):
            continue
        if path.is_symlink():
            return {"status": "blocked", "reason": "repository contains a symlink; unsafe to copy"}
        if path.is_file():
            file_count += 1
            total_bytes += path.stat().st_size
            inspected.append(path)
            if file_count > 20000 or total_bytes > 400 * 1024 * 1024:
                return {"status": "blocked", "reason": "repository exceeds bounded copy limits"}
    def fingerprint() -> str:
        digest = hashlib.sha256()
        for path in sorted(inspected):
            if path.is_symlink() or not path.is_file():
                return "filesystem changed while verifying"
            digest.update(path.relative_to(repo).as_posix().encode("utf-8") + b"\0")
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(128 * 1024), b""):
                    digest.update(chunk)
            digest.update(b"\0")
        return digest.hexdigest()
    original_fingerprint = fingerprint()
    with tempfile.TemporaryDirectory(prefix="citriage-verified-") as tmp:
        copy = Path(tmp) / "checkout"
        shutil.copytree(repo, copy, ignore=IGNORE, symlinks=False)
        # Running pytest executes trusted project code. This is a disposable copy,
        # not an OS sandbox: opt-in is required and network isolation is NOT claimed.
        env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL", "SYSTEMROOT", "SYSTEMDRIVE", "VIRTUAL_ENV") if key in os.environ}
        env["TMPDIR"] = tmp
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONNOUSERSITE"] = "1"
        env["HOME"] = tmp
        argv = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=", "--", *tests]
        begin = time.perf_counter()
        try:
            run = subprocess.run(argv, cwd=copy, env=env, capture_output=True, text=True, timeout=timeout_s, check=False)
        except subprocess.TimeoutExpired:
            return {"status": "timeout", "duration_s": round(time.perf_counter() - begin, 3), "timeout_s": timeout_s}
        duration = round(time.perf_counter() - begin, 3)
        output = (run.stdout + "\n" + run.stderr)[-16000:]
        final_fingerprint = fingerprint()
        observed = sorted({x.selector for x in parse_ci_log(output)})
        expected = set(expected_failures or [])
        if run.returncode == 1:
            status = "reproduced" if expected and expected.intersection(observed) else "other_or_unclassified_test_failure"
        else:
            status = "tests_passed" if run.returncode == 0 else "execution_error"
        if final_fingerprint != original_fingerprint:
            status = "execution_error"
        return {
            "status": status,
            "read_only": {"source_unchanged": final_fingerprint == original_fingerprint,
                          "source_sha256_before": original_fingerprint,
                          "source_sha256_after": final_fingerprint},
            "observed_failing_tests": observed,
            "matched_ci_failures": sorted(expected.intersection(observed)),
            "exit_code": run.returncode,
            "duration_s": duration,
            "selected_tests": list(tests),
            "pytest_output": output,
            "execution_note": "Executed only explicitly approved selectors in a disposable copy. Not OS-isolated.",
        }
