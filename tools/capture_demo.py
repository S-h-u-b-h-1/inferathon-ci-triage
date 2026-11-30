"""Capture genuine fixed CLI runs for an explicitly labeled recorded-output replay."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter


ROOT = Path(__file__).resolve().parents[1]
COMMANDS = (
    ("analyze", ["analyze", "pytest-basetemp", "--mode", "sie"], 0),
    ("approval", ["verify", "pytest-basetemp"], 2),
    ("basetemp", ["verify", "pytest-basetemp", "--mode", "sie", "--approve"], 0),
    ("terminal", ["verify", "pytest-terminal", "--mode", "sie", "--approve"], 0),
    ("collection", ["verify", "pytest-collection", "--mode", "sie", "--approve"], 0),
    ("safety", ["safety-demo"], 0),
    ("uncertainty", ["analyze", "uncertainty-no-selector"], 0),
)


def capture(destination: Path):
    if destination.exists() or not destination.resolve().is_relative_to(ROOT / "artifacts/stage4"):
        raise ValueError("capture needs a new directory inside artifacts/stage4")
    destination.mkdir(parents=True)
    records = []
    for name, args, expected in COMMANDS:
        command = [sys.executable, "-m", "citriage.cli", *args]
        started_at = datetime.now(timezone.utc).isoformat()
        started = perf_counter()
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=180)
        raw = result.stdout.encode()
        (destination / (name + ".txt")).write_bytes(raw)
        (destination / (name + ".stderr.txt")).write_text(result.stderr)
        audit = result.stdout.strip().split("Audit saved in ")[-1]
        if not Path(audit).is_file() or not Path(audit).resolve().is_relative_to(ROOT / "artifacts/agent"):
            raise ValueError(f"{name} did not save its actual investigation audit")
        report = json.loads(Path(audit).read_text())
        if name in ("basetemp", "terminal", "collection"):
            if report["diagnosis"]["status"] != "failure_reproduced":
                raise ValueError(f"{name} did not reproduce")
            if name != "collection" and not report["triage"]["sie"]["used"]:
                raise ValueError("live scoring required in the recorded demonstration")
        records.append({"name": name, "command": command, "started_at_utc": started_at,
                        "duration_s": perf_counter() - started, "exit_code": result.returncode,
                        "stdout_sha256": sha256(raw).hexdigest(), "audit": audit, "report": report})
        (destination / "capture.json").write_text(json.dumps({"schema_version": 1,
            "kind": "genuine_command_capture", "presentation": "Recorded output replay; pauses may be added and local paths redacted. No mocked successful output.",
            "commands": records}, indent=2, sort_keys=True) + "\n")
        if result.returncode != expected:
            raise ValueError(f"{name} exit {result.returncode}, expected {expected}")
    print(f"Captured {len(records)} genuine commands with three independently verified incidents.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    capture(parser.parse_args().output.absolute())
