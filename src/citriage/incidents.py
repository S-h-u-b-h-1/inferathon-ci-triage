"""Validate pinned public CI evidence and replay approved, fixed Docker recipes."""

from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from typing import Any
from uuid import uuid4

from .benchmark import _artifact
from .core import GITHUB_LINE_PREFIX, ANSI, build_report, parse_ci_log, parse_junit_xml
from .github_capture import checkout_from_log, verify_checkout_step


INDEX_SHA256 = "92f18a9972932b6d59d3a82a90216c094dc50927ac191576f220cbfb89a91461"
PRELIMINARY_INDEX_SHA256 = "133a0f2396a4412cf1c491ce1cd43d3f209db6b76aafd2270d0e6fd2f67d9736"
BASE_IMAGE = "python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
ALLOWED_CASES = ("pytest-basetemp", "pytest-popen", "pytest-terminal", "pytest-collection")


def validate_case(path: Path, expected_digest: str) -> dict[str, Any]:
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected_digest:
        raise ValueError(f"incident manifest digest mismatch for {path.name}")
    case = json.loads(raw)
    if case["schema_version"] != 1 or case["origin"] != "authentic_upstream_ci":
        raise ValueError("expected a public upstream CI incident")
    root = path.parent
    payloads = {}
    for name, item in case["artifacts"].items():
        if name == "source.tar.gz":
            file = root / item["path"]
            if (file.is_symlink() or not file.is_file() or not file.resolve().is_relative_to(root.resolve())
                    or file.stat().st_size > 12 * 1024 * 1024 or sha256(file.read_bytes()).hexdigest() != item["sha256"]):
                raise ValueError("source archive missing, unsafe or changed")
        else:
            payloads[name] = _artifact(root, item, max_size=4 * 1024 * 1024)
    run, job, commit = (json.loads(payloads[name + ".json"]) for name in ("run", "job", "commit"))
    checkout = checkout_from_log(payloads["job.log"])
    verify_checkout_step(payloads["job.log"], checkout, job)
    repo = case["repository"].removeprefix("https://github.com/")
    run_url = f"https://github.com/{repo}/actions/runs/{case['run_id']}"
    job_url = f"{run_url}/job/{case['job_id']}"
    if (run["id"] != case["run_id"] or job["id"] != case["job_id"] or job["run_id"] != run["id"]
            or run["status"] != "completed" or job["status"] != "completed" or job["conclusion"] != "failure"
            or job["run_attempt"] != run["run_attempt"] or run["repository"]["full_name"] != repo
            or run["head_sha"] != case["run_head_sha"] or checkout != case["checkout_proof"]
            or checkout["sha"] != case["checkout_sha"] or commit["sha"] != checkout["sha"]
            or case["run_url"] != run_url or job["html_url"] != job_url or case["job_url"] != job_url):
        raise ValueError("incident job, run, repository or actual checkout identity mismatch")
    failures = parse_ci_log(payloads["job.log"])
    actual = [{"test": f.selector, "message": f.message, "line": f.log_line,
               "exception": f.message.split(":", 1)[0]} for f in failures]
    if (not failures or actual != case["expected_failures"]
            or [f.selector for f in failures] != case["reproduction"]["selectors"]):
        raise ValueError("incident failure selectors or messages differ from the original job log")
    lines = [GITHUB_LINE_PREFIX.sub("", ANSI.sub("", line.strip().lstrip("\ufeff")))
             for line in payloads["job.log"].splitlines()]
    environment = case["environment"]
    if (environment["session"] not in lines
            or lines[environment["dependencies_line"] - 1].partition(": ")[2] != environment["dependencies"]):
        raise ValueError("incident dependency or runtime evidence differs from the job log")
    expected_pins = [part for part in environment["dependencies"].split(",") if "pytest @ " not in part]
    if payloads["requirements.txt"].splitlines() != expected_pins:
        raise ValueError("reproduction dependency pins differ from the captured CI environment")
    return case


def load_incidents(index: Path) -> list[tuple[Path, dict[str, Any]]]:
    raw = index.read_bytes()
    if sha256(raw).hexdigest() not in (INDEX_SHA256, PRELIMINARY_INDEX_SHA256):
        raise ValueError("real-CI index digest mismatch")
    entries = json.loads(raw)
    if entries["schema_version"] != 1 or len(entries["cases"]) != 3:
        raise ValueError("the frozen Stage 1 index must contain three incidents")
    cases = []
    for row in entries["cases"]:
        file = index.parent / row["manifest"]
        if file.is_symlink() or not file.resolve().is_relative_to(index.parent.resolve()):
            raise ValueError("unsafe incident manifest path")
        case = validate_case(file, row["sha256"])
        if row["id"] != case["id"] or case["id"] not in ALLOWED_CASES:
            raise ValueError("unknown or mismatched approved incident")
        cases.append((file.parent, case))
    for field in ("id", "checkout_sha", "run_id", "job_id"):
        if len({case[field] for _, case in cases}) != len(cases):
            raise ValueError(f"incidents share {field}; independent cases required")
    return cases


def image_name(case: dict) -> str:
    return f"citriage-stage1-{case['id']}:{case['checkout_sha'][:12]}"


def source_manifest(directory: Path, case: dict) -> dict[str, str]:
    with tarfile.open(directory / "source.tar.gz", "r:gz") as archive:
        members = archive.getmembers()
        prefix = f"pytest-{case['checkout_sha']}"
        if (len(members) > 20000 or len({m.name.rstrip('/') for m in members}) != len(members)
                or sum(m.size for m in members) > 64 * 1024 * 1024
                or any(not (m.isfile() or m.isdir()) or m.name.split("/")[0] != prefix
                       or ".." in Path(m.name).parts or "\\" in m.name
                       or Path(m.name).as_posix() != m.name.rstrip('/') for m in members)):
            raise ValueError("unsafe or excessive upstream source archive")
        return {str(Path(member.name).relative_to(prefix)): sha256(archive.extractfile(member).read()).hexdigest()
                for member in members if member.isfile()}


def observation_status(case: dict, observed: dict) -> tuple[str, list[str]]:
    expected = {row["test"]: row["exception"] for row in case["expected_failures"]}
    collection = all("::" not in test for test in expected)
    failures = (parse_ci_log(observed["stdout"]) if collection else
                parse_junit_xml(observed["junit_xml"]) if observed["junit_xml"] else [])
    matched = [f.selector for f in failures if f.selector in expected
               and re.search(r"\b" + re.escape(expected[f.selector]) + r"\b", f.message)]
    exit_code = 2 if collection else 1
    status = ("reproduced" if observed["exit_code"] == exit_code and set(matched) == expected.keys()
              else "partial_reproduction" if matched else "not_reproduced")
    if observed["timed_out"]:
        status = "timeout"
    if observed["source_sha256_before"] != observed["source_sha256_after"] or observed["installed_source_mismatches"]:
        status = "integrity_error"
    if observed.get("source_manifest_changes"):
        status = "integrity_error"
    if "environment" in observed:
        session = case["environment"]["session"]
        python = re.search(r"Python ([0-9.]+)", session)[1]
        expected_pins = [pin for pin in case["environment"]["dependencies"].split(",") if "pytest @ " not in pin]
        expected_pins.append("pytest==" + re.search(r"pytest-([^, ]+)", session)[1])
        def normalized(pin):
            name, version = pin.split("==", 1)
            return re.sub(r"[-_.]+", "-", name).lower(), version
        installed = dict(normalized(pin) for pin in observed["environment"]["packages"])
        if (observed["environment"]["python"] != python
                or any(installed.get(name) != version for name, version in map(normalized, expected_pins))):
            status = "environment_mismatch"
    return status, matched


def prepare_image(directory: Path, case: dict, *, approved: bool) -> dict:
    if not approved:
        raise ValueError("explicit approval required to build trusted upstream code")
    with TemporaryDirectory(prefix="citriage-build-") as tmp:
        root = Path(tmp)
        expected_source = source_manifest(directory, case)
        with tarfile.open(directory / "source.tar.gz", "r:gz") as archive:
            prefix = f"pytest-{case['checkout_sha']}"
            archive.extractall(root, filter="data")
        (root / prefix).rename(root / "source")
        shutil.copyfile(directory / "requirements.txt", root / "requirements.txt")
        shutil.copyfile(Path(__file__).with_name("incident_runner.py"), root / "runner.py")
        (root / "selectors.json").write_text(json.dumps(case["reproduction"]["selectors"]), encoding="utf-8")
        (root / "source-manifest.json").write_text(json.dumps(expected_source, sort_keys=True), encoding="utf-8")
        session = case["environment"]["session"]
        version = re.search(r"pytest-([^, ]+)", session)
        if not version or not re.fullmatch(r"[a-zA-Z0-9.+]+", version[1]):
            raise ValueError("missing or invalid upstream pytest package version")
        (root / "Dockerfile").write_text(
            f"FROM {BASE_IMAGE}\n"
            "COPY requirements.txt /opt/requirements.txt\n"
            "RUN python -m pip install --no-cache-dir -r /opt/requirements.txt\n"
            "COPY source /opt/source\n"
            f"ENV SETUPTOOLS_SCM_PRETEND_VERSION_FOR_PYTEST={version[1]}\n"
            "RUN python -m pip install --no-cache-dir --no-deps /opt/source\n"
            "COPY runner.py /opt/runner.py\n"
            "COPY selectors.json /opt/selectors.json\n"
            "COPY source-manifest.json /opt/source-manifest.json\n"
            'ENTRYPOINT ["python", "/opt/runner.py"]\n', encoding="utf-8")
        run = subprocess.run(["docker", "build", "--platform", "linux/amd64", "--progress=plain",
                              "--tag", image_name(case), str(root)], capture_output=True, text=True, timeout=600)
        if run.returncode:
            raise ValueError("incident image build failed\n" + (run.stdout + run.stderr)[-6000:])
    image = subprocess.check_output(["docker", "image", "inspect", image_name(case)], text=True)
    return {"image": json.loads(image)[0]["Id"], "build_log": run.stdout + run.stderr}


def reproduce(directory: Path, case: dict, *, approved: bool, selected_tests: list[str] | None = None) -> dict:
    if not approved:
        raise ValueError("explicit approval required to execute trusted upstream tests")
    allowed = case["reproduction"]["selectors"]
    if selected_tests is not None and (len(selected_tests) != len(allowed) or set(selected_tests) != set(allowed)):
        raise ValueError("requested test order differs from the approved incident selectors")
    inspected = json.loads(subprocess.check_output(["docker", "image", "inspect", image_name(case)], text=True, stderr=subprocess.PIPE))[0]
    image_id = inspected["Id"]
    container_name = "citriage-incident-" + uuid4().hex
    command = [
        "docker", "run", "--rm", "--name", container_name, "--platform", "linux/amd64", "--network", "none",
        "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--user", "65534:65534", "--memory", "1g", "--cpus", "1", "--pids-limit", "128",
        "--ulimit", "cpu=100:100", "--tmpfs", "/tmp:rw,nosuid,nodev,size=268435456",
        image_id,
    ]
    if selected_tests is not None:
        command.append(json.dumps(selected_tests))
    try:
        run = subprocess.run(command, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "--force", container_name], capture_output=True, timeout=15)
        raise ValueError("incident container exceeded its 120-second limit") from None
    if run.returncode:
        raise ValueError(f"incident container exited {run.returncode}\n{run.stderr[-1500:]}")
    observed = json.loads(run.stdout)
    if selected_tests is not None and observed["command"][observed["command"].index("--") + 1:] != selected_tests:
        raise ValueError("incident image did not execute the requested test order; rebuild the recipe")
    expected_source_sha256 = sha256(json.dumps(source_manifest(directory, case), sort_keys=True).encode()).hexdigest()
    if observed.get("source_manifest_sha256") != expected_source_sha256:
        raise ValueError("container source identity differs from the pinned checkout archive")
    collection = all("::" not in row["test"] for row in case["expected_failures"])
    failures = (parse_ci_log(observed["stdout"]) if collection else
                parse_junit_xml(observed["junit_xml"]) if observed["junit_xml"] else [])
    status, matched = observation_status(case, observed)
    observed.update(
        incident_id=case["id"], checkout_sha=case["checkout_sha"], container_command=command,
        matched_failures=matched, observed_failures=[{"test": f.selector, "message": f.message} for f in failures],
        status=status, failure_kind="collection_error" if collection else "test_failure",
        limitation=case["reproduction"]["environment_limit"],
    )
    return observed


def audit_incidents(index: Path, *, prepare: bool = False, execute: bool = False,
                    approved: bool = False, output: Path | None = None,
                    saved_results: Path | None = None) -> dict:
    cases = load_incidents(index)
    index_digest = sha256(index.read_bytes()).hexdigest()
    if (prepare or execute) and not approved:
        raise ValueError("approval required before preparing or running the pinned upstream recipes")
    if output is not None and output.exists():
        raise FileExistsError(f"result directory already exists: {output}")
    saved = json.loads(saved_results.read_text(encoding="utf-8")) if saved_results else None
    if saved and (saved["index_sha256"] != index_digest or saved["case_count"] != 3
                  or len({row["id"] for row in saved["cases"]}) != 3):
        raise ValueError("saved reproduction report belongs to a different incident collection")
    reports = []
    if output is not None:
        output.mkdir(parents=True)
    for directory, case in cases:
        build = prepare_image(directory, case, approved=approved) if prepare else None
        row = {
            "id": case["id"], "job_url": case["job_url"], "checkout_sha": case["checkout_sha"],
            "manifest_sha256": sha256((directory / "manifest.json").read_bytes()).hexdigest(),
            "evidence_valid": True, "failures": case["expected_failures"], "status": "not_run",
        }
        triage = build_report((directory / "job.log").read_text(encoding="utf-8"), [],
                              ci_time=case["completed_at"])
        row["triage"] = {
            "status": triage["status"], "recommendations": triage["recommendations"],
            "source_sha256": triage["source_sha256"], "sie": triage["sie"],
        }
        if execute:
            observed = reproduce(directory, case, approved=approved)
            row.update(status=observed["status"], reproduction=observed)
        elif saved:
            previous = next((r for r in saved["cases"] if r["id"] == case["id"]), None)
            if previous is None or previous["manifest_sha256"] != row["manifest_sha256"]:
                raise ValueError("saved reproduction belongs to different incident inputs")
            observed = previous["reproduction"]
            expected_source_sha256 = sha256(json.dumps(source_manifest(directory, case), sort_keys=True).encode()).hexdigest()
            if observed.get("source_manifest_sha256") != expected_source_sha256:
                raise ValueError("saved container source identity differs from the pinned checkout archive")
            for kind in ("stdout", "junit_xml"):
                artifact = previous.get("outputs", {}).get(kind)
                if artifact:
                    text = _artifact(saved_results.parent, artifact, max_size=4 * 1024 * 1024)
                    if text != observed[kind]:
                        raise ValueError("saved test output differs from the reproduction report")
            if (observed["checkout_sha"] != case["checkout_sha"]
                    or observed["source_sha256_before"] != observed["source_sha256_after"]
                    or observed["installed_source_mismatches"]):
                raise ValueError("saved reproduction failed checkout integrity")
            status, _ = observation_status(case, observed)
            if previous["status"] != status:
                raise ValueError("saved reproduction status does not match the original selectors and exceptions")
            row.update(status=previous["status"], reproduction=observed, verification="saved_result_revalidated")
        if output is not None and "reproduction" in row:
            row["outputs"] = {}
            for key, suffix in (("stdout", "log"), ("junit_xml", "xml")):
                text = row["reproduction"].get(key)
                if text is None:
                    continue
                name = f"{case['id']}.{suffix}"
                raw = text.encode("utf-8")
                with (output / name).open("xb") as stream:
                    stream.write(raw)
                row["outputs"][key] = {"path": name, "sha256": sha256(raw).hexdigest()}
        if output is not None and build is not None:
            (output / f"{case['id']}.build.log").write_text(build["build_log"], encoding="utf-8")
        reports.append(row)
    load_incidents(index)
    report = {
        "schema_version": 1, "index_sha256": index_digest, "case_count": len(reports),
        "reproduced": sum(row["status"] == "reproduced" for row in reports),
        "partial": sum(row["status"] == "partial_reproduction" for row in reports),
        "inputs_unchanged": True, "execution": "fresh" if execute else "saved" if saved else "not_requested",
        "cases": reports,
    }
    if output is not None:
        with (output / "report.json").open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report
