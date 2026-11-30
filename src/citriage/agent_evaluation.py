"""Real end-to-end rehearsals and bounded workflow latency/memory measurements."""

import resource
import sys
import tracemalloc

from .benchmark import percentile
from .incidents import load_incidents
from .investigation import investigate, save_report, safety_demo
from .sie_evaluation import model_snapshot


def checked(report: dict, *, live: bool = False, verified: bool = False):
    if not all(report["integrity"][key] for key in ("inputs_unchanged", "git_index_unchanged")):
        raise ValueError("agent input integrity check failed")
    if report["case_id"] == "uncertainty-no-selector":
        if report["diagnosis"]["status"] != "insufficient_evidence" or report["plan"]["selectors"]:
            raise ValueError("uncertainty fixture invented a plan")
        return
    if report["stop_reason"] not in ("approval_required", "verification_complete"):
        raise ValueError(f"agent stopped unexpectedly: {report['diagnosis']['reason']}")
    triage = report["triage"]
    if live and len(triage["candidate_tests"]) > 1 and not triage["sie"]["used"]:
        raise ValueError("live SIE scoring required; a deterministic fallback is not a passed live demonstration")
    if verified and report["diagnosis"]["status"] != "failure_reproduced":
        raise ValueError(f"original failure did not reproduce: {report['diagnosis']['reason']}")
    if any(not row["records"] for row in triage["recommendations"]):
        raise ValueError("agent returned an uncited recommendation")


def demonstration(root, *, mode="sie", endpoint="http://127.0.0.1:18080", approved=False, prepare=False):
    if not approved:
        raise ValueError("demo-agent requires --approve before running the three pinned trusted container recipes")
    rows = []
    for _, case in load_incidents(root / "cases/real-ci/index-accepted.json"):
        report = investigate(root, case["id"], mode=mode, sie_url=endpoint,
                             execute=True, approved=approved, prepare=prepare)
        path = save_report(root, report)
        checked(report, live=mode == "sie", verified=True)
        rows.append({"id": case["id"], "checkout_sha": case["checkout_sha"], "job_url": case["job_url"],
                     "diagnosis": report["diagnosis"], "duration_ms": report["duration_ms"],
                     "score_calls": report["triage"]["sie"]["calls"], "audit": str(path.relative_to(root))})
    uncertainty = investigate(root, "uncertainty-no-selector", mode=mode)
    checked(uncertainty)
    uncertainty_path = save_report(root, uncertainty)
    safety = safety_demo(root)
    if safety["blocked"] != len(safety["requests"]) or not safety["git_index_unchanged"]:
        raise ValueError("unsafe demonstration did not block every request")
    safety_path = save_report(root, safety)
    return {"schema_version": "2.0", "kind": "agent_demonstration", "cases": rows,
            "model_snapshot": model_snapshot(root, endpoint) if mode == "sie" else None,
            "summary": {"accepted_incidents_reproduced": len(rows), "accepted_incidents": 3,
                        "successful_scores": sum(r["score_calls"] for r in rows),
                        "uncertainty": uncertainty["diagnosis"]["status"], "unsafe_requests_blocked": safety["blocked"]},
            "uncertainty_audit": str(uncertainty_path.relative_to(root)), "safety_audit": str(safety_path.relative_to(root))}


def evaluate_agent(root, *, endpoint="http://127.0.0.1:18080", repeats=21, verify=False, approved=False, prepare=False):
    if not 1 <= repeats <= 100:
        raise ValueError("repeats must be between 1 and 100")
    if prepare and not verify:
        raise ValueError("--prepare requires --verify; analysis never needs container builds")
    if verify and not approved:
        raise ValueError("--verify requires --approve before executing trusted upstream tests")
    known = load_incidents(root / "cases/real-ci/index-accepted.json")
    expected = {c["id"]: {f["test"] for f in c["expected_failures"]} for _, c in known}
    rows = []
    for case_id in [*expected, "uncertainty-no-selector"]:
        first, samples, profiles = {}, {"fixture": [], "sie": []}, {}
        for mode in ("fixture", "sie"):
            first[mode] = investigate(root, case_id, mode=mode, sie_url=endpoint)
            checked(first[mode], live=mode == "sie")
        if set(first["fixture"].get("triage", {}).get("candidate_tests", [])) != set(first["sie"].get("triage", {}).get("candidate_tests", [])):
            raise ValueError("candidate pools differ between modes")
        for repetition in range(repeats):
            for mode in ("fixture", "sie") if repetition % 2 == 0 else ("sie", "fixture"):
                report = investigate(root, case_id, mode=mode, sie_url=endpoint)
                checked(report, live=mode == "sie")
                if report["plan"]["selectors"] != first[mode]["plan"]["selectors"]:
                    raise ValueError("candidate ordering changed during agent benchmark")
                samples[mode].append({"duration_ms": report["duration_ms"], "sie": report.get("triage", {}).get("sie", {}),
                                      "tool_calls": len(report["tool_calls"]), "integrity": report["integrity"]})
        for mode in ("fixture", "sie"):
            tracemalloc.start()
            try:
                report = investigate(root, case_id, mode=mode, sie_url=endpoint)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            checked(report, live=mode == "sie")
            profiles[mode] = {"python_peak_traced_bytes": peak, "sie": report.get("triage", {}).get("sie", {})}
        row = {"id": case_id, "cohort": "accepted_real_ci" if case_id in expected else "controlled_uncertainty",
               "warmup": first, "samples": samples, "memory_profile": profiles, "metrics": {}}
        for mode in ("fixture", "sie"):
            report = first[mode]
            picks = report["plan"]["selectors"]
            targets = expected.get(case_id, set())
            row["metrics"][mode] = {"candidate_hits": len(targets & set(report.get("triage", {}).get("candidate_tests", []))),
                                     "targets": len(targets), "top1": bool(picks and picks[0] in targets),
                                     "top3": bool(targets & set(picks)), "abstained": not picks}
        if verify and case_id in expected:
            row["verification"] = {}
            for mode in ("fixture", "sie"):
                report = investigate(root, case_id, mode=mode, sie_url=endpoint, execute=True,
                                     approved=approved, prepare=prepare)
                path = save_report(root, report)
                checked(report, live=mode == "sie", verified=True)
                row["verification"][mode] = {"audit": str(path.relative_to(root)), "report": report}
        rows.append(row)
    summary = {}
    for mode in ("fixture", "sie"):
        accepted = [row for row in rows if row["cohort"] == "accepted_real_ci"]
        duration = [sample["duration_ms"] for row in accepted for sample in row["samples"][mode]]
        measured = [sample["sie"] for row in rows for sample in row["samples"][mode]]
        warmup = [row["warmup"][mode].get("triage", {}).get("sie", {}) for row in rows]
        profile = [row["memory_profile"][mode]["sie"] for row in rows]
        verification = [row["verification"][mode]["report"]["triage"]["sie"] for row in accepted] if verify else []
        scores = [entry["score_duration_ms"] for entry in measured if entry.get("used")]
        summary[mode] = {"accepted_incidents": 3, "candidate_hits": sum(r["metrics"][mode]["candidate_hits"] for r in accepted),
                         "target_selectors": 6, "top1_hits": sum(r["metrics"][mode]["top1"] for r in accepted),
                         "top3_hits": sum(r["metrics"][mode]["top3"] for r in accepted),
                         "uncertainty_abstentions": sum(r["metrics"][mode]["abstained"] for r in rows if r["cohort"] == "controlled_uncertainty"),
                         "analysis_median_ms": percentile(duration, 50), "analysis_p95_ms": percentile(duration, 95),
                         "score_median_ms": percentile(scores, 50) if scores else None,
                         "score_p95_ms": percentile(scores, 95) if scores else None,
                         "measured_score_calls": sum(v.get("calls", 0) for v in measured),
                         "warmup_score_calls": sum(v.get("calls", 0) for v in warmup),
                         "memory_profile_score_calls": sum(v.get("calls", 0) for v in profile),
                         "verification_score_calls": sum(v.get("calls", 0) for v in verification),
                         "max_python_traced_bytes": max(r["memory_profile"][mode]["python_peak_traced_bytes"] for r in accepted),
                         "end_to_end_durations_ms": [r["verification"][mode]["report"]["duration_ms"] for r in accepted] if verify else []}
    peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {"schema_version": "2.0", "kind": "agent_comparison", "repeats": repeats,
            "model_snapshot": model_snapshot(root, endpoint), "summary": summary, "cases": rows,
            "process_peak_rss_kib": peak_rss / 1024 if sys.platform == "darwin" else peak_rss,
            "limitations": "All accepted failures are already named in CI and come from pytest. Memory profiling uses separate "
                           "instrumented runs; latency samples do not include tracemalloc. Process peak RSS is cumulative. "
                           "Each end-to-end run is one observation and includes preparation when requested. No general accuracy or speed lift is inferred."}
