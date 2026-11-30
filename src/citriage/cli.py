"""User-facing entrypoint for a bounded, auditable CI failure triage workflow."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

from .core import build_report, read_history
from .executor import verify_in_copy

ROOT = Path(__file__).resolve().parents[2]


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="citriage", description="Evidence-backed CI failure triage and approved verification")
    sub = p.add_subparsers(dest="action", required=True)
    for action in ("analyze", "verify"):
        agent = sub.add_parser(action, help="inspect an authentic case" if action == "analyze" else "verify a fixed incident plan in a restricted container")
        agent.add_argument("case_id")
        agent.add_argument("--mode", choices=["fixture", "sie"], default="fixture")
        agent.add_argument("--sie-url", default="http://127.0.0.1:18080")
        agent.add_argument("--expected-sha", help="refuse a stale or different checkout identity")
        agent.add_argument("--output", type=Path, help="new report inside artifacts/agent; default creates a unique directory")
        agent.add_argument("--json", action="store_true")
        if action == "verify":
            agent.add_argument("--approve", action="store_true", help="approve only the pinned trusted container recipe and selectors")
            agent.add_argument("--prepare", action="store_true", help="build pinned image first; requires approval and dependency downloads")
    safety = sub.add_parser("safety-demo", help="demonstrate blocked commands, writes, traversal and selectors without executing them")
    safety.add_argument("--json", action="store_true")
    for action in ("demo-agent", "benchmark-agent"):
        agent = sub.add_parser(action, help="run the bounded agent workflow on frozen real cases and explicit negative cases")
        if action == "demo-agent":
            agent.add_argument("--mode", choices=["fixture", "sie"], default="sie")
        agent.add_argument("--sie-url", default="http://127.0.0.1:18080")
        agent.add_argument("--approve", action="store_true")
        agent.add_argument("--prepare", action="store_true")
        if action == "benchmark-agent":
            agent.add_argument("--repeats", type=int, default=21)
            agent.add_argument("--verify", action="store_true", help="also run each accepted case once per mode")
    run = sub.add_parser("triage", help="inspect saved pytest CI output and supporting records")
    source = run.add_mutually_exclusive_group(required=True)
    source.add_argument("--log", type=Path, help="saved pytest terminal CI log")
    source.add_argument("--junit", type=Path, help="saved JUnit XML test-results artifact")
    run.add_argument("--history", type=Path, help="optional dated prior failure records")
    run.add_argument("--history-only", action="store_true", help="disable direct current-CI candidate evidence, for baseline comparison")
    run.add_argument("--repo", type=Path, help="trusted Python repository (required for --execute)")
    run.add_argument("--ci-time", help="ISO-8601 CI observation time; excludes records not strictly earlier")
    run.add_argument("--mode", choices=["fixture", "sie"], default="fixture")
    run.add_argument("--sie-url", default="http://127.0.0.1:18080")
    run.add_argument("--sie-model", default="cross-encoder/ms-marco-MiniLM-L-6-v2")
    run.add_argument("--execute", action="store_true", help="request verification by running bounded pytest selectors")
    run.add_argument("--approve-trusted-repo", action="store_true", help="confirm code in --repo may be executed in disposable copy")
    run.add_argument("--json", action="store_true")
    run.add_argument("--audit", type=Path, help="write JSON audit outside inspected source checkout")
    cap = sub.add_parser("capture-github", help="read-only capture of one failing GitHub Actions job")
    cap.add_argument("--repo", required=True, help="GitHub owner/name")
    cap.add_argument("--run", type=int, required=True, help="workflow run ID")
    cap.add_argument("--job", type=int, required=True, help="failing job ID")
    cap.add_argument("--out", type=Path, required=True, help="new evidence directory (must not exist)")
    incident = sub.add_parser("audit-real", help="audit the three pinned public CI incidents")
    incident.add_argument("--index", type=Path, default=Path("cases/real-ci/index-accepted.json"))
    incident.add_argument("--results", type=Path, help="revalidate saved reproduction report")
    incident.add_argument("--prepare", action="store_true", help="build pinned Docker images and install CI dependencies")
    incident.add_argument("--reproduce", action="store_true", help="rerun fixed selectors inside restricted offline containers")
    incident.add_argument("--approve-trusted-repos", action="store_true", help="approve only the pinned upstream recipes")
    incident.add_argument("--output", type=Path, help="new directory for write-once test results")
    incident.add_argument("--json", action="store_true")
    compare = sub.add_parser("compare-sie", help="compare deterministic and live local SIE ranking on frozen cases")
    compare.add_argument("--root", type=Path, default=Path.cwd(), help="sprint project containing the pinned evidence")
    compare.add_argument("--sie-url", default="http://127.0.0.1:18080")
    compare.add_argument("--repeats", type=int, default=21)
    compare.add_argument("--verify", action="store_true", help="execute both accepted-incident plans in restricted containers")
    compare.add_argument("--prepare", action="store_true", help="prepare the fixed incident container recipes")
    compare.add_argument("--approve-trusted-repos", action="store_true")
    compare.add_argument("--output", type=Path, help="new JSON report file, refuses to overwrite")
    bench = sub.add_parser("benchmark", help="replay hash-pinned CI artifacts (does not run tests)")
    bench.add_argument("--manifest", type=Path, required=True)
    bench.add_argument("--mode", choices=["fixture", "sie"], default="fixture")
    bench.add_argument("--sie-url", default="http://127.0.0.1:18080")
    bench.add_argument("--json", action="store_true")
    demo = sub.add_parser("demo", help="run three controlled owned-repository cases; not real-world CI evaluation")
    demo.add_argument("--mode", choices=["fixture", "sie"], default="fixture")
    demo.add_argument("--sie-url", default="http://127.0.0.1:18080")
    return p


def execute(args: argparse.Namespace) -> dict:
    source_path = args.log if args.log else args.junit
    if source_path.stat().st_size > 4 * 1024 * 1024 or (args.history and args.history.stat().st_size > 8 * 1024 * 1024):
        raise ValueError("CI artifact or failure history exceeds input size limit")
    log = source_path.read_text(encoding="utf-8")
    history = read_history(args.history) if args.history else []
    report = build_report(log, history, mode=args.mode, sie_endpoint=args.sie_url,
                          model=args.sie_model, ci_time=args.ci_time,
                          source_format="junit-xml" if args.junit else "pytest-log",
                          ci_only=not args.history_only)
    if args.execute:
        if not args.repo:
            report["execution"] = {"status": "blocked", "reason": "--repo is required for verification"}
        else:
            tests = [r["test"] for r in report["recommendations"]]
            report["execution"] = verify_in_copy(args.repo, tests, approved=args.approve_trusted_repo, expected_failures=[f["selector"] for f in report["ci_failures"]])
    report["audit"].append({"action": "verify_selected_tests", "status": report["execution"]["status"]})
    return report


def _readable(report: dict) -> str:
    lines = ["CI Triage Agent — evidence-backed incident report", f"Status: {report['status']}"]
    for i, item in enumerate(report["recommendations"], 1):
        lines.append(f"{i}. {item['test']} (tier {item['evidence_tier']})")
        for rec in item["records"]:
            lines.append(f"   [{rec['evidence_kind']}] {rec['id']}: {rec['source']} | {rec['summary']}")
    if report.get("reason"):
        lines.append(f"Reason: {report['reason']}")
    if report["uncovered_ci_failures"]:
        lines.append("Uncovered selectors: " + ", ".join(report["uncovered_ci_failures"]))
    if report.get("limitations"):
        lines.extend("Limit: " + line for line in report["limitations"])
    lines.append(f"SIE used: {report['sie']['used']}")
    if report["sie"].get("fallback"):
        lines.append(f"SIE fallback: {report['sie']['reason']}. Using deterministic evidence ranking.")
    execution = report["execution"]
    lines.append(f"Verification: {execution['status']}")
    if "pytest_output" in execution:
        lines.append(execution["pytest_output"][-1500:])
    return "\n".join(lines)


def _demo(args: argparse.Namespace) -> None:
    import tempfile
    import subprocess
    import sys
    import shutil
    base = ROOT / "samples" / "trusted_repo"
    for case in ("shipping", "surcharge", "pickup"):
        with tempfile.TemporaryDirectory(prefix="citriage-owned-demo-") as temp:
            repo = Path(temp) / "checkout"
            shutil.copytree(base, repo)
            # These are controlled demonstration faults; no claim of public CI provenance.
            filename = repo / "ledger" / "rules.py"
            source = filename.read_text(encoding="utf-8")
            if case == "shipping":
                source = source.replace("return subtotal >= 100", "return subtotal > 100")
            elif case == "surcharge":
                source = source.replace("return total + 5", "return total + missing_fee")
            else:
                source = source.replace("return f\"Pickup for {name}\"", "return \"Pickup ready\"")
            filename.write_text(source, encoding="utf-8")
            testname = {"shipping": "test_shipping", "surcharge": "test_surcharge", "pickup": "test_pickup"}[case]
            selector = f"tests/test_rules.py::{testname}"
            env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONDONTWRITEBYTECODE="1")
            probe = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=", selector],
                                   capture_output=True, text=True, cwd=repo, env=env, timeout=60)
            log = probe.stdout + "\n" + probe.stderr
            history = ROOT / "samples" / "history" / "controlled.json"
            report = build_report(log, read_history(history), mode=args.mode, sie_endpoint=args.sie_url)
            chosen = [r["test"] for r in report["recommendations"]]
            report["execution"] = verify_in_copy(repo, chosen, approved=True, expected_failures=[selector])
            print(f"=== CONTROLLED {case.upper()} CASE ===")
            print(_readable(report))
            if report["execution"]["status"] != "reproduced" or selector not in chosen:
                raise SystemExit(f"demo {case} failed to reproduce selected test")
    # Unsafe attempt must block.
    blocked = verify_in_copy(base, ["../../etc/passwd"], approved=True)
    print("=== SAFETY BLOCK ===")
    print(json.dumps(blocked, sort_keys=True))
    if blocked["status"] != "blocked":
        raise SystemExit("unsafe selector was not blocked")


def main() -> None:
    args = _parser().parse_args()
    if args.action in ("analyze", "verify", "safety-demo", "demo-agent", "benchmark-agent"):
        from .investigation import investigate, readable_report, save_report, safety_demo
        try:
            if args.action == "safety-demo":
                report = safety_demo(ROOT)
                path = save_report(ROOT, report)
                print(json.dumps(report, indent=2) if args.json else f"Blocked {report['blocked']}/{len(report['requests'])} unsafe requests; executed commands {report['executed_commands']}; index unchanged {report['git_index_unchanged']}")
            elif args.action in ("demo-agent", "benchmark-agent"):
                from .agent_evaluation import demonstration, evaluate_agent
                report = (demonstration(ROOT, mode=args.mode, endpoint=args.sie_url, approved=args.approve, prepare=args.prepare)
                          if args.action == "demo-agent" else evaluate_agent(ROOT, endpoint=args.sie_url, repeats=args.repeats,
                                                                           verify=args.verify, approved=args.approve, prepare=args.prepare))
                path = save_report(ROOT, report)
                print(json.dumps(report["summary"], indent=2, sort_keys=True))
            else:
                if args.output:
                    from .investigation import validate_output
                    validate_output(ROOT, args.output)
                report = investigate(ROOT, args.case_id, mode=args.mode, sie_url=args.sie_url,
                                     expected_sha=args.expected_sha, execute=args.action == "verify",
                                     approved=getattr(args, "approve", False), prepare=getattr(args, "prepare", False))
                path = save_report(ROOT, report, output=args.output)
                print(json.dumps(report, indent=2, sort_keys=True) if args.json else readable_report(report))
            if not getattr(args, "json", False):
                print(f"Audit saved in {path}")
            if args.action == "verify" and report["diagnosis"]["status"] in ("verification_blocked", "environment_mismatch", "insufficient_evidence"):
                raise SystemExit(2)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
            raise SystemExit(f"citriage: {type(error).__name__}: {error}") from error
        return
    if args.action == "compare-sie":
        from .sie_evaluation import evaluate
        try:
            if args.output and args.output.exists():
                raise FileExistsError(f"comparison report already exists: {args.output}")
            report = evaluate(args.root.resolve(), endpoint=args.sie_url, repeats=args.repeats,
                              verify=args.verify, prepare=args.prepare, approved=args.approve_trusted_repos)
            if args.output:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                with args.output.open("x", encoding="utf-8") as stream:
                    stream.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
        except (OSError, ValueError, KeyError, ImportError, RuntimeError, subprocess.SubprocessError) as exc:
            raise SystemExit(f"citriage: {type(exc).__name__}: {exc}") from exc
        for cohort, modes in report["summary"].items():
            print(cohort)
            for mode, result in modes.items():
                print(f"  {mode} · candidates {result['candidate_hits']}/{result['target_selectors']} · "
                      f"top 1 {result['top1_hits']}/{result['cases']} · top 3 {result['top3_hits']}/{result['cases']} · "
                      f"abstentions {result['abstentions']} · score calls {result['measured_score_calls']} "
                      f"+ {result['warmup_score_calls']} warmup")
                if result["inference"]["samples"]:
                    latency = result["inference"]
                    print(f"    score median/P95 {latency['median_ms']:.1f}/{latency['p95_ms']:.1f} ms")
        for case in report["cases"]:
            print(f"{case['id']} · changed order {case['changed_order']} · "
                  f"first test {case['sie']['recommendations'][0]['test']}")
        if args.output:
            print(f"Scoring inputs, responses and timings saved in {args.output}.")
        return
    if args.action == "audit-real":
        from .incidents import audit_incidents
        try:
            report = audit_incidents(args.index, prepare=args.prepare, execute=args.reproduce,
                                     approved=args.approve_trusted_repos, output=args.output,
                                     saved_results=args.results)
        except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
            raise SystemExit(f"citriage: {type(exc).__name__}: {exc}") from exc
        if args.json:
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            for case in report["cases"]:
                print(f"{case['id']} · {case['checkout_sha']} · {case['status']}")
            print(f"Evidence valid {report['case_count']}/3; reproduced {report['reproduced']}/3; "
                  f"results {report['execution']}; evidence unchanged {report['inputs_unchanged']}")
        if (args.reproduce or args.results) and report["reproduced"] != 3:
            raise SystemExit(2)
        return
    if args.action == "demo":
        _demo(args)
        return
    if args.action == "capture-github":
        from .github_capture import capture_job
        try:
            receipt = capture_job(args.repo, args.run, args.job, args.out,
                                  token=os.environ.get("GITHUB_TOKEN"))
        except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
            raise SystemExit(f"citriage: {type(exc).__name__}: {exc}") from exc
        print(json.dumps(receipt, indent=2, sort_keys=True))
        return
    if args.action == "benchmark":
        from .benchmark import benchmark
        try:
            report = benchmark(args.manifest, mode=args.mode, sie_url=args.sie_url)
        except (OSError, ValueError, ImportError, RuntimeError, KeyError) as exc:
            raise SystemExit(f"citriage: {type(exc).__name__}: {exc}") from exc
        if args.json:
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            print(f"Benchmark ({report['mode']}): {report['case_count']} cases, "
                  f"top-1 {report['top1_hits']}/{report['regression_cases']}, "
                  f"top-3 {report['top3_hits']}/{report['regression_cases']}, "
                  f"abstentions {report['abstentions']}, "
                  f"SIE calls {report['sie_calls']}, "
                  f"median/P95 {report['median_ms']}/{report['p95_ms']} ms")
            for item in report['cases']:
                print(f"  {item['id']}: {item['origin']}; "
                      f"top3={item['top3_hit']} picks={item['predicted_tests']}")
        return
    try:
        report = execute(args)
        if args.audit:
            if args.repo and args.audit.resolve().is_relative_to(args.repo.resolve()):
                raise ValueError("audit path must be outside inspected source repository")
            args.audit.parent.mkdir(parents=True, exist_ok=True)
            args.audit.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, RuntimeError, ImportError) as exc:
        raise SystemExit(f"citriage: {type(exc).__name__}: {exc}") from exc
    print(json.dumps(report, indent=2, sort_keys=True) if args.json else _readable(report))


if __name__ == "__main__":
    main()
