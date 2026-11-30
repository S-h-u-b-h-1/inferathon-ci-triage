"""Compare deterministic and live SIE ranking on frozen, separately labeled evidence."""

from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import platform
from time import perf_counter_ns

from .benchmark import _artifact, percentile
from .core import build_report, parse_junit_xml, read_history
from .incidents import audit_incidents, load_incidents, prepare_image, reproduce


MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


def cases(root: Path) -> list[dict]:
    index = root / "cases/real-ci/index-accepted.json"
    receipts = root / "cases/real-ci/verified-reproduction/report.json"
    verified = audit_incidents(index, saved_results=receipts)
    reports = {row["id"]: row for row in verified["cases"]}
    result = []
    for directory, case in load_incidents(index):
        result.append({
            "id": case["id"], "cohort": "accepted_real_ci", "log": directory / "job.log",
            "history": [], "ci_time": case["completed_at"],
            "expected": set(reports[case["id"]]["reproduction"]["matched_failures"]),
            "directory": directory, "incident": case,
            "provenance": {
                "manifest_sha256": reports[case["id"]]["manifest_sha256"],
                "job_url": case["job_url"], "checkout_sha": case["checkout_sha"],
                "outcomes_sha256": sha256(receipts.read_bytes()).hexdigest(),
            },
        })
    controlled = root / "samples/benchmark-controlled.json"
    for row in json.loads(controlled.read_text(encoding="utf-8"))["cases"]:
        _artifact(controlled.parent, row["ci_artifact"], max_size=4 * 1024 * 1024)
        _artifact(controlled.parent, row["history_artifact"], max_size=8 * 1024 * 1024)
        result.append({
            "id": row["id"], "cohort": "controlled", "log": controlled.parent / row["ci_artifact"]["path"],
            "history": read_history(controlled.parent / row["history_artifact"]["path"]),
            "ci_time": row.get("ci_time"), "expected": set(row["expected_failing_tests"]),
            "provenance": {"manifest_sha256": sha256(controlled.read_bytes()).hexdigest(),
                           "label_kind": "existing owned controlled outcomes"},
        })
    preliminary = root / "cases/real-ci/reproduction/report.json"
    partial = next(row for row in json.loads(preliminary.read_text())["cases"] if row["id"] == "pytest-popen")
    directory, incident = next((d, c) for d, c in load_incidents(root / "cases/real-ci/index.json")
                               if c["id"] == "pytest-popen")
    failing = {f.selector for f in parse_junit_xml(partial["reproduction"]["junit_xml"])}
    result.append({
        "id": "pytest-popen", "cohort": "exploratory_partial_reproduction", "log": directory / "job.log",
        "history": [], "ci_time": incident["completed_at"], "expected": failing,
        "provenance": {"job_url": incident["job_url"], "outcomes_sha256": sha256(preliminary.read_bytes()).hexdigest(),
                       "limitation": "Two failures reproduced; the third CI assertion passed locally. Excluded from accepted incidents."},
    })
    return result


def metrics(report: dict, expected: set[str]) -> dict:
    picks = [row["test"] for row in report["recommendations"]]
    candidates = set(report["candidate_tests"])
    return {
        "candidate_hits": len(candidates & expected), "target_selectors": len(expected),
        "top1": bool(picks and picks[0] in expected), "top3": bool(expected.intersection(picks)),
        "abstained": not picks, "passing_or_unconfirmed_picks": sorted(set(picks) - expected),
    }


def timings(values: list[float]) -> dict:
    if not values:
        return {"samples": 0, "median_ms": None, "p95_ms": None}
    return {"samples": len(values), "median_ms": percentile(values, 50), "p95_ms": percentile(values, 95)}


def model_snapshot(root: Path, endpoint: str) -> dict:
    from httpx import Client
    from sie_sdk import SIEClient
    with Client(base_url=endpoint, trust_env=False, follow_redirects=False, timeout=5) as transport:
        with SIEClient(endpoint, api_key="", remote="forbid", http_client=transport) as client:
            metadata = client.get_model(MODEL)
    revision = metadata.get("revision")
    if not isinstance(revision, str) or not metadata.get("loaded"):
        raise ValueError("local SIE did not expose a loaded model revision")
    snapshot = root / ".hf-cache/hub/models--cross-encoder--ms-marco-MiniLM-L-6-v2/snapshots" / revision
    return {"revision": revision, "server_model_metadata": metadata,
            "files": {file.relative_to(snapshot).as_posix(): sha256(file.read_bytes()).hexdigest()
                      for file in sorted(snapshot.rglob("*")) if file.is_file()}}


def evaluate(root: Path, *, endpoint: str, repeats: int, verify: bool = False, approved: bool = False,
             prepare: bool = False) -> dict:
    if not 1 <= repeats <= 100:
        raise ValueError("repeats must be between 1 and 100")
    if (verify or prepare) and not approved:
        raise ValueError("approval required before executing the pinned incident recipes")
    inputs = cases(root)
    rows = []
    for case in inputs:
        if prepare and case["cohort"] == "accepted_real_ci":
            prepare_image(case["directory"], case["incident"], approved=approved)

        def review(mode):
            return build_report(case["log"].read_text(encoding="utf-8"), case["history"], mode=mode,
                                sie_endpoint=endpoint, model=MODEL, ci_time=case["ci_time"])

        baseline = review("fixture")
        warmup = review("sie")
        if len(baseline["candidate_tests"]) > 1 and not warmup["sie"]["used"]:
            raise ValueError(f"live SIE score required for {case['id']}: {warmup['sie'].get('reason')}")
        first = {"fixture": baseline, "sie": warmup}
        samples = {"fixture": [], "sie": []}
        stable = True
        for number in range(repeats):
            for mode in ("fixture", "sie") if number % 2 == 0 else ("sie", "fixture"):
                started = perf_counter_ns()
                current = review(mode)
                elapsed = (perf_counter_ns() - started) / 1e6
                if set(current["candidate_tests"]) != set(baseline["candidate_tests"]):
                    raise ValueError("SIE changed the supported candidate set")
                if mode == "sie" and len(baseline["candidate_tests"]) > 1 and not current["sie"]["used"]:
                    raise ValueError(f"live SIE request failed for {case['id']}")
                if any(not recommendation["records"] for recommendation in current["recommendations"]):
                    raise ValueError("uncited recommendation in SIE comparison")
                stable &= current["recommendations"] == first[mode]["recommendations"]
                samples[mode].append({"elapsed_ms": elapsed, "sie": current["sie"]})
        before = [row["test"] for row in baseline["recommendations"]]
        after = [row["test"] for row in warmup["recommendations"]]
        movement = [
            {"test": test, "fixture_rank": before.index(test) + 1 if test in before else None,
             "sie_rank": after.index(test) + 1 if test in after else None}
            for test in sorted(case["expected"])
        ]
        row = {
            "id": case["id"], "cohort": case["cohort"], "provenance": case["provenance"],
            "source_sha256": baseline["source_sha256"], "expected": sorted(case["expected"]),
            "candidate_tests": baseline["candidate_tests"], "fixture": baseline, "sie": warmup,
            "metrics": {mode: metrics(report, case["expected"]) for mode, report in first.items()},
            "samples": samples, "stable_order_and_citations": stable,
            "changed_order": before != after, "relevant_movement": movement,
        }
        if verify and case["cohort"] == "accepted_real_ci":
            row["verification"] = {}
            for mode in ("fixture", "sie"):
                started = perf_counter_ns()
                report = review(mode)
                selected = [item["test"] for item in report["recommendations"]]
                observed = reproduce(case["directory"], case["incident"], approved=approved, selected_tests=selected)
                row["verification"][mode] = {
                    "end_to_end_ms": (perf_counter_ns() - started) / 1e6,
                    "ranking": report["sie"], "observation": observed,
                }
                if observed["status"] != "reproduced":
                    raise ValueError(f"Stage 1 failure did not reproduce in {mode} for {case['id']}")
        rows.append(row)
    summary = {}
    for cohort in sorted({case["cohort"] for case in inputs}):
        selected = [row for row in rows if row["cohort"] == cohort]
        summary[cohort] = {}
        for mode in ("fixture", "sie"):
            measured = [sample for row in selected for sample in row["samples"][mode]]
            score_times = [sample["sie"]["score_duration_ms"] for sample in measured if sample["sie"]["used"]]
            summary[cohort][mode] = {
                "cases": len(selected), "candidate_hits": sum(row["metrics"][mode]["candidate_hits"] for row in selected),
                "target_selectors": sum(row["metrics"][mode]["target_selectors"] for row in selected),
                "top1_hits": sum(row["metrics"][mode]["top1"] for row in selected),
                "top3_hits": sum(row["metrics"][mode]["top3"] for row in selected),
                "abstentions": sum(row["metrics"][mode]["abstained"] for row in selected),
                "ranking": timings([sample["elapsed_ms"] for sample in measured]),
                "inference": timings(score_times), "measured_score_calls": len(score_times),
                "warmup_score_calls": sum(row[mode]["sie"].get("calls", 0) for row in selected),
                "changed_order_cases": sum(row["changed_order"] for row in selected) if mode == "sie" else 0,
                "relevant_promotions": sum(
                    entry["fixture_rank"] is not None and entry["sie_rank"] is not None
                    and entry["sie_rank"] < entry["fixture_rank"]
                    for row in selected for entry in row["relevant_movement"]) if mode == "sie" else 0,
                "relevant_demotions": sum(
                    entry["fixture_rank"] is not None and entry["sie_rank"] is not None
                    and entry["sie_rank"] > entry["fixture_rank"]
                    for row in selected for entry in row["relevant_movement"]) if mode == "sie" else 0,
            }
    # Validate the original Stage 1 inputs again after all ranking and execution.
    load_incidents(root / "cases/real-ci/index-accepted.json")
    return {
        "schema_version": 1, "model": MODEL, "model_snapshot": model_snapshot(root, endpoint),
        "endpoint": endpoint, "sdk_version": version("sie-sdk"),
        "server_version": version("sie-server"), "python": platform.python_version(), "platform": platform.platform(),
        "repeats": repeats, "summary": summary, "cases": rows, "source_integrity_verified": True,
        "limits": "Failure selectors are already named in CI. Hits measure prioritization of observed failures. "
                  "Controlled and partially reproduced outcomes have separate denominators.",
    }
