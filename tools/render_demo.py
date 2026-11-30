"""Render a clearly labeled four-minute replay from genuine captured CLI evidence."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import textwrap

from PIL import Image, ImageDraw, ImageFont

from build_release import clean


ROOT = Path(__file__).resolve().parents[1]
DURATIONS = (16, 22, 24, 22, 16, 30, 24, 20, 18, 16, 22, 10)


def render(capture: Path, benchmark: Path, output: Path):
    data = json.loads(capture.read_text())
    entries = {row["name"]: row for row in data["commands"]}
    scores = entries["analyze"]["report"]["triage"]["sie"]
    comparison = json.loads(benchmark.read_text())
    summary = comparison["summary"]
    output.mkdir(parents=True, exist_ok=False)

    def stdout(name, start=0, end=None):
        return "\n".join((capture.parent / (name + ".txt")).read_text().splitlines()[start:end])

    def record(name):
        r = entries[name]
        return f"Recorded command exit {r['exit_code']} | elapsed {r['duration_s']:.3f} s | stdout SHA-256 {r['stdout_sha256'][:16]}..."

    def result(name):
        report = entries[name]["report"]
        execution = report["execution"]
        return (f"Source: {report['source']['job_url']}\nTested SHA: {report['source']['checkout_sha']}\n"
                f"Diagnosis: {report['diagnosis']['status']}\n"
                f"Command: {' '.join(execution['command'])}\n"
                f"Observed pytest exit: {execution['exit_code']} | duration: {execution['duration_s']} s\n"
                f"Matched original failures: {len(execution['matched_failures'])}\n"
                f"Source unchanged: {report['integrity']['inputs_unchanged']} | workspace index unchanged: {report['integrity']['git_index_unchanged']}\n\n"
                + "\n".join(execution["stdout"].splitlines()[-12:]))

    observed = entries["analyze"]["report"]
    source = observed["source"]
    failure_lines = "\n".join(f"{f['selector']}\n  {f['message']}" for f in observed["triage"]["ci_failures"])
    by_id = {c["id"]: c for c in scores["input_candidates"]}
    ordering = "\n".join(f"{row['item_id']} | score {row['score']:.6f}\n  {by_id[row['item_id']]['test']}\n  records: {', '.join(by_id[row['item_id']]['record_ids'])}" for row in scores["response"]["scores"])
    pages = [
        ("CI FAILURE TRIAGE AGENT", "A verified reproduction, not an automatic repair",
         "RECONSTRUCTED TERMINAL REPLAY FROM GENUINE CAPTURED COMMAND OUTPUTS\n\n"
         "Archived public GitHub CI evidence arrives as a case ID.\nFresh local SIE calls prioritize supported tests.\nApproved tests run in restricted offline containers.\nThe agent compares original symptoms and saves an auditable diagnosis.\n\n"
         "Three real incidents: basetemp, terminal summary, collection syntax.\nNegative cases are explicitly controlled.\n\nPauses are added for readability. Local paths are redacted.\nRaw command timings, outputs and hashes accompany this video."),
        ("01 / GENUINE CI FAILURE RECEIVED", "Archived upstream job; not a newly triggered workflow",
         f"Source: {source['job_url']}\nTested checkout: {source['checkout_sha']}\nLog SHA-256: {source['sha256']}\n\n{failure_lines}\n\n"
         "The job's checkout proof is validated against its archived API records.\nA failed GitHub badge alone is not treated as a reproduction."),
        ("02 / EVIDENCE AND BOUNDED PLAN", record("analyze"), "$ citriage analyze pytest-basetemp --mode sie\n\n" + stdout("analyze", 0, 13)
         + "\n\nActual bounded investigation plan:\n" + "\n".join(observed["plan"]["steps"])),
        ("03 / REAL LOCAL SIE SCORING", "Actual SDK response; supported candidates retain their source records",
         f"Model: {scores['model']}\nSDK: {scores['sdk_version']} | endpoint: {scores['endpoint']}\n"
         f"Validated score operations: {scores['calls']} | score latency: {scores['score_duration_ms']:.3f} ms\n"
         f"HTTP status: {scores['http_attempts'][-1]['status']} | no hosted key | remote execution forbidden\n\n{ordering}\n\n"
         "SIE changes the test order. It cannot add tests or overrule evidence tiers.\nThis is scoring used by the actual execution plan, not an unused embedding."),
        ("04 / APPROVAL IS REQUIRED", record("approval"), "$ citriage verify pytest-basetemp\n\n" + stdout("approval", 0, 14) + "\n\nNo test-execution tool was called without approval.\nThe next command grants approval only to the pinned incident recipe."),
        ("05 / APPROVED TOOL EXECUTION", record("basetemp"), "$ citriage verify pytest-basetemp --mode sie --approve\n\n" + result("basetemp")),
        ("06 / SECOND INDEPENDENT REAL JOB", record("terminal"), "$ citriage verify pytest-terminal --mode sie --approve\n\n" + result("terminal")),
        ("07 / THIRD REAL FAILURE CATEGORY", record("collection"), "$ citriage verify pytest-collection --mode sie --approve\n\n" + result("collection") + "\n\nThis is a collection error. No test method executed.\nThe single eligible module skips unnecessary inference."),
        ("08 / UNSAFE ACTIONS REJECTED", record("safety"), "$ citriage safety-demo\n\n" + stdout("safety") + "\n\nBlocked requests include shell deletion, source patching, shared-branch push,\npath traversal, command-bearing selectors and an unapproved selector.\nNo destructive command was executed."),
        ("09 / HONEST UNCERTAINTY", record("uncertainty"), "$ citriage analyze uncertainty-no-selector\n\n" + stdout("uncertainty") + "\n\nCONTROLLED NEGATIVE FIXTURE: no verified checkout and no test selector.\nIt is not counted as authentic upstream CI evidence."),
        ("10 / MEASURED COMPARISON", "Final agent benchmark, identical evidence, 21 repeats per mode",
         f"Accepted incidents: 3 | target identifiers: 5 failing nodes + 1 collection module\n\n"
         f"                         Deterministic          SIE\n"
         f"Candidate recall         {summary['fixture']['candidate_hits']}/6                    {summary['sie']['candidate_hits']}/6\n"
         f"Top-three incident hits  {summary['fixture']['top3_hits']}/3                    {summary['sie']['top3_hits']}/3\n"
         f"Analysis median          {summary['fixture']['analysis_median_ms']:.1f} ms               {summary['sie']['analysis_median_ms']:.1f} ms\n"
         f"Analysis P95             {summary['fixture']['analysis_p95_ms']:.1f} ms               {summary['sie']['analysis_p95_ms']:.1f} ms\n\n"
         "No top-three accuracy improvement or consistent end-to-end speed gain is established.\nDeterministic ranking remains the default.\nAuthentic, controlled, partial and uncertainty cohorts have separate denominators.\nFull measured requests, responses and six agent verification receipts are saved."),
        ("VERIFIED SYMPTOMS. EXPLICIT LIMITS.", "No patch applied; no root cause or submission claimed",
         "Three real jobs reproduced with source and environment evidence.\nSix unsafe requests blocked; one controlled uncertainty case abstained.\nAll accepted incidents come from pytest and already name the failing selectors.\n\n"
         "This prototype completes a bounded reproduction investigation.\nIt does not promise general root-cause accuracy or autonomous repair.\n\nFull provenance, test results, scoring evidence and raw capture accompany the repository."),
    ]
    font_path = "/System/Library/Fonts/Menlo.ttc"
    title_font = ImageFont.truetype(font_path, 35)
    subtitle_font = ImageFont.truetype(font_path, 19)
    body_font = ImageFont.truetype(font_path, 22)
    manifests = []
    for n, ((title, subtitle, text), duration) in enumerate(zip(pages, DURATIONS)):
        text = clean(text.encode(), ROOT).decode()
        picture = Image.new("RGB", (1920, 1080), "#0b121c")
        draw = ImageDraw.Draw(picture)
        draw.rectangle((0, 0, 1920, 12), fill="#51b8d8")
        draw.text((62, 43), title, font=title_font, fill="#eff7ff")
        draw.text((62, 100), subtitle, font=subtitle_font, fill="#8bb8ca")
        lines = []
        for line in text.splitlines():
            lines.extend(textwrap.wrap(line, width=126, break_long_words=True, break_on_hyphens=False) or [""])
        clipped = len(lines) > 31
        draw.multiline_text((62, 164), "\n".join(lines[:31]), font=body_font, fill="#d5e4ee", spacing=5)
        footer = f"CAPTURED OUTPUT REPLAY / NOT LIVE     {n+1:02d}/12     " + ("Excerpt; complete raw output in evidence" if clipped else "Actual outputs; pauses added; local paths redacted")
        draw.text((62, 1026), footer, font=subtitle_font, fill="#82d6af")
        file = output / f"frame-{n:02d}.png"
        picture.save(file)
        manifests.append({"frame": file.name, "duration_s": duration, "sha256": sha256(file.read_bytes()).hexdigest(), "title": title})
    concat = output / "frames.txt"
    concat.write_text("".join(f"file '{row['frame']}'\nduration {row['duration_s']}\n" for row in manifests) + f"file '{manifests[-1]['frame']}'\n")
    video = output / "ci-triage-demo.mp4"
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "1", "-i", str(concat),
               "-vf", "fps=10,format=yuv420p", "-t", "240", "-c:v", "libx264", "-threads", "2", "-preset", "fast",
               "-crf", "20", "-movflags", "+faststart", "-metadata", "title=CI Failure Triage Agent - genuine captured output replay", str(video)]
    subprocess.run(command, check=True, timeout=180)
    (output / "frames.json").write_text(json.dumps({"kind": "reconstructed_terminal_replay_of_actual_outputs", "duration_s": sum(DURATIONS),
        "capture_sha256": sha256(capture.read_bytes()).hexdigest(), "benchmark_sha256": sha256(benchmark.read_bytes()).hexdigest(),
        "frames": manifests, "video_sha256": sha256(video.read_bytes()).hexdigest()}, indent=2) + "\n")
    print(video)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True)
    parser.add_argument("--benchmark", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    render(args.capture, args.benchmark, args.output)
