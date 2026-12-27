"""Project 3: Automated PR Code Review (Level 3 — Parallel Read-Only Subagents + CLAUDE.md)

Cross-platform Python orchestrator using only the Python standard library + Claude Code CLI.
Zero API keys are stored in code: Claude Code CLI uses your local login or ANTHROPIC_API_KEY.

Pipeline:
    CLAUDE.md + user_service.py + pr.diff
       -> [Parallel Read-Only Specialists: Security | Bugs | Style] (Claude Haiku)
       -> [Deterministic Python Merger & Merge Gate] ($0.0000 AI cost)
       -> review-report.md + review-report.json

Usage:
    python review_pr.py
    python review_pr.py --model haiku --max-budget 0.05
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

SEVERITY_RANK = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
MAX_SEVERITY_BY_REVIEWER = {
    "security": "CRITICAL",
    "bugs": "CRITICAL",
    "style": "MEDIUM",  # Defense-in-depth: style nits can NEVER trigger BLOCK_PR
}
REVIEWERS = ("security", "bugs", "style")


def resolve_claude_bin() -> str:
    """Locate the Claude Code CLI executable across Windows, macOS, and Linux."""
    claude_bin = shutil.which("claude") or shutil.which("claude.cmd")
    if not claude_bin:
        raise FileNotFoundError(
            "Could not find 'claude' on PATH. Install Claude Code CLI first."
        )
    return claude_bin


def run_specialist(
    reviewer: str,
    repo_dir: Path,
    schema_str: str,
    model: str,
    max_budget: float,
    timeout_s: int = 90,
) -> dict[str, Any]:
    """Run one read-only specialist reviewer against the repo + CLAUDE.md."""
    prompt_path = repo_dir / "reviewers" / f"{reviewer}.md"
    prompt = prompt_path.read_text(encoding="utf-8")

    cmd = [
        resolve_claude_bin(),
        "-p",
        prompt,
        "--model",
        model,
        "--tools",
        "Read,Grep,Glob",
        "--disallowedTools",
        "Edit,Write,Bash",
        "--permission-mode",
        "dontAsk",
        "--no-session-persistence",
        "--max-budget-usd",
        f"{max_budget:.2f}",
        "--output-format",
        "json",
        "--json-schema",
        schema_str,
    ]

    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=repo_dir,
        stdin=subprocess.DEVNULL,  # Critical: prevents claude -p from waiting on stdin EOF
        text=True,
        capture_output=True,
        encoding="utf-8",
        timeout=timeout_s,
        check=False,
    )
    elapsed_s = round(time.perf_counter() - t0, 2)

    if proc.returncode != 0:
        raise RuntimeError(
            f"[{reviewer}] Claude CLI failed (rc={proc.returncode}): "
            f"{proc.stderr.strip() or proc.stdout.strip()}"
        )

    raw = json.loads(proc.stdout)
    structured = raw.get("structured_output")
    if not isinstance(structured, dict):
        raise RuntimeError(f"[{reviewer}] Missing structured_output in CLI response.")

    return {
        "reviewer": reviewer,
        "elapsed_s": elapsed_s,
        "cost_usd": float(raw.get("total_cost_usd", 0.0)),
        "num_turns": int(raw.get("num_turns", 0)),
        "permission_denials": raw.get("permission_denials", []),
        "verdict": structured["verdict"],
        "summary": structured["summary"],
        "findings": structured["findings"],
    }


def merge_and_gate(
    results: list[dict[str, Any]],
    wall_clock_s: float,
) -> dict[str, Any]:
    """Deterministic merger & merge gate ($0.0000 AI cost, 0% hallucination)."""
    ordered_results = sorted(results, key=lambda r: REVIEWERS.index(r["reviewer"]))

    merged_findings: list[dict[str, Any]] = []
    clamped_count = 0
    for res in ordered_results:
        max_sev = MAX_SEVERITY_BY_REVIEWER.get(res["reviewer"], "CRITICAL")
        max_rank = SEVERITY_RANK[max_sev]
        for f in res["findings"]:
            item = dict(f)
            item["reviewer"] = res["reviewer"]
            if SEVERITY_RANK.get(item["severity"], 99) < max_rank:
                item["original_severity"] = item["severity"]
                item["severity"] = max_sev
                clamped_count += 1
            merged_findings.append(item)

    merged_findings.sort(
        key=lambda f: (
            SEVERITY_RANK.get(f["severity"], 99),
            f["file"],
            int(f["line"]),
            f["rule_id"],
        )
    )

    counts = {sev: 0 for sev in SEVERITY_RANK}
    for f in merged_findings:
        sev = f["severity"]
        if sev in counts:
            counts[sev] += 1

    # Strict deterministic merge gate
    if counts["CRITICAL"] > 0 or counts["HIGH"] > 0:
        final_gate = "BLOCK_PR"
        gate_reason = (
            f"Blocked by {counts['CRITICAL']} CRITICAL and {counts['HIGH']} HIGH findings."
        )
    elif counts["MEDIUM"] > 0 or counts["LOW"] > 0:
        final_gate = "NEEDS_CHANGES"
        gate_reason = (
            f"Changes requested for {counts['MEDIUM']} MEDIUM and {counts['LOW']} LOW findings."
        )
    else:
        final_gate = "APPROVE"
        gate_reason = "No violations found against CLAUDE.md."

    sequential_s = round(sum(r["elapsed_s"] for r in ordered_results), 2)
    total_cost = round(sum(r["cost_usd"] for r in ordered_results), 6)
    speedup = round(sequential_s / wall_clock_s, 2) if wall_clock_s > 0 else 1.0

    return {
        "final_gate": final_gate,
        "gate_reason": gate_reason,
        "severity_counts": counts,
        "clamped_findings": clamped_count,
        "total_findings": len(merged_findings),
        "timing": {
            "parallel_wall_clock_s": round(wall_clock_s, 2),
            "sequential_sum_s": sequential_s,
            "speedup_x": speedup,
        },
        "total_cost_usd": total_cost,
        "reviewers": [
            {
                "reviewer": r["reviewer"],
                "verdict": r["verdict"],
                "findings_count": len(r["findings"]),
                "num_turns": r["num_turns"],
                "elapsed_s": r["elapsed_s"],
                "cost_usd": round(r["cost_usd"], 6),
                "summary": r["summary"],
            }
            for r in ordered_results
        ],
        "findings": merged_findings,
    }


def render_markdown_report(report: dict[str, Any]) -> str:
    """Format a clean GitHub-ready PR review markdown report."""
    lines = [
        "# Automated PR Code Review Report",
        "",
        f"**Final Merge Gate:** `{report['final_gate']}`  ",
        f"**Reason:** {report['gate_reason']}  ",
        f"**Total Findings:** {report['total_findings']} "
        f"(CRITICAL: {report['severity_counts']['CRITICAL']}, "
        f"HIGH: {report['severity_counts']['HIGH']}, "
        f"MEDIUM: {report['severity_counts']['MEDIUM']}, "
        f"LOW: {report['severity_counts']['LOW']})",
        "",
        "## Parallel Specialist Breakdown",
        "",
        "| Specialist | Verdict | Findings | Turns | Time (s) | Cost (USD) |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for r in report["reviewers"]:
        lines.append(
            f"| `{r['reviewer']}` | `{r['verdict']}` | {r['findings_count']} | "
            f"{r['num_turns']} | {r['elapsed_s']:.2f}s | `${r['cost_usd']:.4f}` |"
        )

    t = report["timing"]
    lines.extend(
        [
            "",
            f"**Parallel Wall-Clock Time:** `{t['parallel_wall_clock_s']:.2f}s` "
            f"(vs `{t['sequential_sum_s']:.2f}s` sequential → **{t['speedup_x']:.2f}x faster**)  ",
            f"**Total API Cost:** `${report['total_cost_usd']:.4f}` (Deterministic Merger: `$0.0000`)",
            "",
            "## Findings (Sorted by Severity)",
            "",
        ]
    )

    if not report["findings"]:
        lines.append("_No issues found._")
    else:
        for idx, f in enumerate(report["findings"], start=1):
            lines.extend(
                [
                    f"### {idx}. [{f['severity']}] `{f['rule_id']}` — `{f['file']}:{f['line']}` *(via `{f['reviewer']}`)*",
                    f"- **Issue:** {f['issue']}",
                    f"- **Suggested Fix:** {f['fix']}",
                    "",
                ]
            )

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run 3 parallel read-only PR reviewers against CLAUDE.md."
    )
    parser.add_argument("--model", default="haiku", help="Claude model alias (default: haiku)")
    parser.add_argument(
        "--max-budget",
        type=float,
        default=0.05,
        help="Max USD budget per specialist reviewer (default: 0.05)",
    )
    parser.add_argument(
        "--fail-on-block",
        action="store_true",
        help="Exit with code 1 when final gate is BLOCK_PR (useful in CI)",
    )
    args = parser.parse_args()

    repo_dir = Path(__file__).resolve().parent
    schema_obj = json.loads((repo_dir / "review-schema.json").read_text(encoding="utf-8"))
    schema_str = json.dumps(schema_obj, separators=(",", ":"))

    print("Launching 3 read-only specialist reviewers in parallel (security, bugs, style)...")
    t_start = time.perf_counter()
    results: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=len(REVIEWERS)) as pool:
        future_map = {
            pool.submit(
                run_specialist,
                reviewer,
                repo_dir,
                schema_str,
                args.model,
                args.max_budget,
            ): reviewer
            for reviewer in REVIEWERS
        }
        for future in as_completed(future_map):
            res = future.result()
            results.append(res)
            print(
                f"  [done] {res['reviewer']:<8} | verdict={res['verdict']:<13} | "
                f"findings={len(res['findings'])} | {res['elapsed_s']:5.2f}s | ${res['cost_usd']:.4f}"
            )

    wall_clock_s = time.perf_counter() - t_start
    report = merge_and_gate(results, wall_clock_s)
    md_text = render_markdown_report(report)

    (repo_dir / "review-report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    (repo_dir / "review-report.md").write_text(md_text, encoding="utf-8")

    print("\n" + "=" * 68)
    print(f"FINAL MERGE GATE : {report['final_gate']}")
    print(f"REASON           : {report['gate_reason']}")
    print(
        f"TIMING           : {report['timing']['parallel_wall_clock_s']:.2f}s parallel "
        f"(vs {report['timing']['sequential_sum_s']:.2f}s sequential -> "
        f"{report['timing']['speedup_x']:.2f}x faster)"
    )
    print(f"TOTAL API COST   : ${report['total_cost_usd']:.4f} (Merger: $0.0000)")
    print("REPORTS SAVED    : review-report.md, review-report.json")
    print("=" * 68)

    if args.fail_on_block and report["final_gate"] == "BLOCK_PR":
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
