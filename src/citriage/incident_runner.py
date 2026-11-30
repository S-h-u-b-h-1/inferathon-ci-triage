"""Fixed test recipe executed inside the restricted incident container."""

from hashlib import sha256
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import resource
import shutil
import signal
import subprocess
import sys
import time


def fingerprint(root: Path) -> str:
    digest = sha256()
    for file in sorted(root.rglob("*")):
        if file.is_file():
            digest.update(file.relative_to(root).as_posix().encode() + b"\0")
            digest.update(file.read_bytes())
    return digest.hexdigest()


def main():
    original = Path("/opt/source")
    before = fingerprint(original)
    source_manifest = json.loads(Path("/opt/source-manifest.json").read_text(encoding="utf-8"))
    source_manifest_sha256 = sha256(json.dumps(source_manifest, sort_keys=True).encode()).hexdigest()
    source_changes = [name for name, digest in source_manifest.items()
                      if not (original / name).is_file() or sha256((original / name).read_bytes()).hexdigest() != digest]
    import _pytest
    import pytest

    source_mismatches = []
    for package in (_pytest, pytest):
        name = package.__name__
        installed = Path(package.__file__).parent
        for source in (original / "src" / name).rglob("*.py"):
            built = installed / source.relative_to(original / "src" / name)
            if not built.is_file() or built.read_bytes() != source.read_bytes():
                source_mismatches.append(source.relative_to(original).as_posix())
    root = Path("/tmp/checkout")
    shutil.copytree(original, root)
    os.chdir(root)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (4 * 1024 * 1024, 4 * 1024 * 1024))
    selected = json.loads(Path("/opt/selectors.json").read_text(encoding="utf-8"))
    if len(sys.argv) > 1:
        requested = json.loads(sys.argv[1])
        if (not isinstance(requested, list) or len(requested) != len(selected)
                or set(requested) != set(selected)):
            raise ValueError("requested order differs from the approved incident selectors")
        selected = requested
    command = [sys.executable, "-m", "coverage", "run", "-m", "pytest",
               "--color=no", "--junitxml=/tmp/results.xml", "--", *selected]
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp", "TMPDIR": "/tmp",
        "LANG": "C.UTF-8", "CI": "1", "PYTHONWARNDEFAULTENCODING": "1",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    }
    started = time.monotonic()
    timed_out = False
    with Path("/tmp/test-output.txt").open("wb") as output:
        process = subprocess.Popen(command, env=env, stdout=output, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            code = process.wait(timeout=90)
        except subprocess.TimeoutExpired:
            timed_out = True
            os.killpg(process.pid, signal.SIGKILL)
            code = process.wait()
    report = {
        "schema_version": 1, "command": command, "exit_code": code, "timed_out": timed_out,
        "duration_s": round(time.monotonic() - started, 3),
        "peak_test_process_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        "environment": {
            "python": platform.python_version(), "platform": platform.platform(),
            "machine": platform.machine(), "env": env,
            "packages": sorted(f"{p.metadata['Name']}=={p.version}" for p in importlib.metadata.distributions()),
        },
        "source_sha256_before": before, "source_sha256_after": fingerprint(original),
        "installed_source_mismatches": source_mismatches,
        "source_manifest_sha256": source_manifest_sha256, "source_manifest_changes": source_changes,
        "stdout": Path("/tmp/test-output.txt").read_text(encoding="utf-8", errors="replace"),
        "junit_xml": Path("/tmp/results.xml").read_text(encoding="utf-8") if Path("/tmp/results.xml").exists() else None,
    }
    print(json.dumps(report))


if __name__ == "__main__":
    main()
