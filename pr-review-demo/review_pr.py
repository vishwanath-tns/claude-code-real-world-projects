"""Project 3: Automated PR Code Review (Level 3 — Parallel Read-Only Subagents + CLAUDE.md)

Cross-platform Python orchestrator using only the Python standard library + Claude Code CLI.
Zero API keys are stored in code: Claude Code CLI uses your local login or ANTHROPIC_API_KEY.

Pipeline:
    CLAUDE.md + user_service.py + pr.diff
       -> [Parallel Read-Only Specialists: Security | Bugs | Style] (Claude Haiku)
       -> [Deterministic Python Merger & Merge Gate] ($0.0000 AI cost)
       -> review-report.md + review-report.json
       -> traces/<YYYY-MM-DD_HH-MM-SS>/ (full input/output & turn-by-turn JSON trace)

Usage:
    python review_pr.py
    python review_pr.py --model haiku --max-budget 0.05
    python review_pr.py --no-trace
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SEVERITY_RANK = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
MAX_SEVERITY_BY_REVIEWER = {
    "security": "CRITICAL",
    "bugs": "CRITICAL",
    "style": "MEDIUM",  # Defense-in-depth: style nits can NEVER trigger BLOCK_PR
}
REVIEWERS = ("security", "bugs", "style")


def now_timestamps() -> dict[str, str]:
    """Return synchronized local + UTC ISO timestamps and display format."""
    local_dt = datetime.now().astimezone()
    utc_dt = local_dt.astimezone(timezone.utc)
    return {
        "local_iso": local_dt.isoformat(timespec="milliseconds"),
        "utc_iso": utc_dt.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "local_display": local_dt.strftime("%Y-%m-%d %H:%M:%S %Z").strip(),
        "run_folder": local_dt.strftime("%Y-%m-%d_%H-%M-%S"),
    }


def resolve_claude_bin() -> str:
    """Locate the Claude Code CLI executable across Windows, macOS, and Linux."""
    claude_bin = shutil.which("claude") or shutil.which("claude.cmd")
    if not claude_bin:
        raise FileNotFoundError(
            "Could not find 'claude' on PATH. Install Claude Code CLI first."
        )
    return claude_bin


def _stringify_tool_result(content: Any) -> str:
    """Convert a Claude tool_result content payload (str or block list) to readable text."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                if item.get("type") == "text" and isinstance(item.get("text"), str):
                    parts.append(item["text"])
                else:
                    parts.append(json.dumps(item, ensure_ascii=False, indent=2))
            else:
                parts.append(str(item))
        return "\n".join(parts)
    return json.dumps(content, ensure_ascii=False, indent=2)


def parse_stream_json(stdout_text: str) -> dict[str, Any]:
    """Parse Claude CLI `--output-format stream-json --verbose` NDJSON into structured turns."""
    events: list[dict[str, Any]] = []
    for raw_line in stdout_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            obj = {"type": "unparsed", "raw": raw_line}
        events.append(obj)

    init_event: dict[str, Any] | None = None
    init_event_index: int | None = None
    result_event: dict[str, Any] | None = None
    result_event_index: int | None = None

    # Index all tool_result blocks by tool_use_id so we can pair them with tool_use calls
    tool_results_by_id: dict[str, dict[str, Any]] = {}
    for idx, ev in enumerate(events):
        ev_type = ev.get("type")
        if ev_type == "system" and ev.get("subtype") == "init" and init_event is None:
            init_event = ev
            init_event_index = idx
        elif ev_type == "result":
            result_event = ev
            result_event_index = idx
        elif ev_type == "user":
            msg = ev.get("message") or {}
            content = msg.get("content")
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        tid = block.get("tool_use_id")
                        if tid:
                            text_val = _stringify_tool_result(block.get("content"))
                            tool_results_by_id[tid] = {
                                "event_index": idx,
                                "is_error": bool(block.get("is_error", False)),
                                "content": text_val,
                                "size_chars": len(text_val),
                                "line_count": len(text_val.splitlines()) if text_val else 0,
                                "tool_use_result": ev.get("tool_use_result"),
                            }

    turns: list[dict[str, Any]] = []
    turns_by_msg_id: dict[str, dict[str, Any]] = {}
    tool_counts: dict[str, int] = {}

    for idx, ev in enumerate(events):
        if ev.get("type") != "assistant":
            continue
        msg = ev.get("message") or {}
        msg_id = msg.get("id") or f"event-{idx}"
        content = msg.get("content")
        texts: list[str] = []
        thinkings: list[str] = []
        tool_calls: list[dict[str, Any]] = []

        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "text":
                    texts.append(block.get("text", ""))
                elif btype == "thinking":
                    thinkings.append(block.get("thinking", ""))
                elif btype == "tool_use":
                    tool_name = block.get("name", "unknown")
                    tool_id = block.get("id", "")
                    tool_counts[tool_name] = tool_counts.get(tool_name, 0) + 1
                    paired = tool_results_by_id.get(tool_id)
                    tool_calls.append(
                        {
                            "id": tool_id,
                            "name": tool_name,
                            "event_index": idx,
                            "input": block.get("input", {}),
                            "result": paired,
                        }
                    )
        elif isinstance(content, str) and content:
            texts.append(content)

        if msg_id in turns_by_msg_id:
            turn = turns_by_msg_id[msg_id]
            turn["event_indices"].append(idx)
            if msg.get("stop_reason"):
                turn["stop_reason"] = msg.get("stop_reason")
            if msg.get("usage"):
                turn["usage"] = msg.get("usage")
            turn["texts"].extend(texts)
            turn["thinkings"].extend(thinkings)
            turn["tool_calls"].extend(tool_calls)
        else:
            turn = {
                "turn_number": len(turns) + 1,
                "event_index": idx,
                "event_indices": [idx],
                "message_id": msg.get("id"),
                "model": msg.get("model"),
                "stop_reason": msg.get("stop_reason"),
                "usage": msg.get("usage", {}),
                "texts": texts,
                "thinkings": thinkings,
                "tool_calls": tool_calls,
            }
            turns.append(turn)
            turns_by_msg_id[msg_id] = turn

    return {
        "event_count": len(events),
        "init_event_index": init_event_index,
        "init": init_event,
        "turns": turns,
        "tool_counts": tool_counts,
        "total_tool_calls": sum(tool_counts.values()),
        "result_event_index": result_event_index,
        "result": result_event,
    }


def _display_cmd(cmd: list[str], prompt_ref: str, schema_ref: str) -> list[str]:
    """Create a readable copy of the CLI command (replacing huge inline prompt/schema with file refs)."""
    out: list[str] = []
    i = 0
    while i < len(cmd):
        tok = cmd[i]
        if i == 0:
            out.append("claude")
            i += 1
        elif tok == "-p" and i + 1 < len(cmd):
            out.extend(["-p", f"<contents of {prompt_ref}>"])
            i += 2
        elif tok == "--json-schema" and i + 1 < len(cmd):
            out.extend(["--json-schema", f"<contents of {schema_ref}>"])
            i += 2
        else:
            out.append(tok)
            i += 1
    return out


def run_specialist(
    reviewer: str,
    repo_dir: Path,
    schema_obj: dict[str, Any],
    schema_str: str,
    model: str,
    max_budget: float,
    trace_run_dir: Path | None = None,
    timeout_s: int = 90,
) -> dict[str, Any]:
    """Run one read-only specialist reviewer against the repo + CLAUDE.md."""
    prompt_rel = f"reviewers/{reviewer}.md"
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
        "stream-json",
        "--verbose",
        "--json-schema",
        schema_str,
    ]

    started_ts = now_timestamps()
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
    finished_ts = now_timestamps()

    parsed = parse_stream_json(proc.stdout)
    raw_result = parsed.get("result") or {}

    if trace_run_dir is not None:
        call_dir = trace_run_dir / reviewer
        call_dir.mkdir(parents=True, exist_ok=True)
        (call_dir / "input-prompt.md").write_text(prompt, encoding="utf-8")
        (call_dir / "input-schema.json").write_text(
            json.dumps(schema_obj, indent=2) + "\n", encoding="utf-8"
        )
        (call_dir / "raw-stdout.ndjson").write_text(proc.stdout, encoding="utf-8")
        (call_dir / "raw-stderr.txt").write_text(proc.stderr, encoding="utf-8")
        (call_dir / "parsed-turns.json").write_text(
            json.dumps(parsed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        call_meta = {
            "reviewer": reviewer,
            "started_at_local": started_ts["local_iso"],
            "started_at_utc": started_ts["utc_iso"],
            "started_display": started_ts["local_display"],
            "finished_at_local": finished_ts["local_iso"],
            "finished_at_utc": finished_ts["utc_iso"],
            "finished_display": finished_ts["local_display"],
            "elapsed_s": elapsed_s,
            "exit_code": proc.returncode,
            "model_requested": model,
            "model_resolved": (parsed.get("init") or {}).get("model"),
            "max_budget_usd": max_budget,
            "command_display": _display_cmd(cmd, prompt_rel, "review-schema.json"),
            "event_count": parsed["event_count"],
            "turn_count": len(parsed["turns"]),
            "num_turns_cli": int(raw_result.get("num_turns", 0)) if raw_result else 0,
            "tool_counts": parsed["tool_counts"],
            "total_tool_calls": parsed["total_tool_calls"],
            "cost_usd": float(raw_result.get("total_cost_usd", 0.0)) if raw_result else 0.0,
            "usage": raw_result.get("usage", {}) if raw_result else {},
            "permission_denials": raw_result.get("permission_denials", []) if raw_result else [],
            "verdict": (raw_result.get("structured_output") or {}).get("verdict")
            if isinstance(raw_result.get("structured_output"), dict)
            else None,
            "findings_count": len((raw_result.get("structured_output") or {}).get("findings", []))
            if isinstance(raw_result.get("structured_output"), dict)
            else 0,
        }
        (call_dir / "call-meta.json").write_text(
            json.dumps(call_meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    if proc.returncode != 0:
        raise RuntimeError(
            f"[{reviewer}] Claude CLI failed (rc={proc.returncode}): "
            f"{proc.stderr.strip() or proc.stdout.strip()}"
        )

    if not raw_result:
        raise RuntimeError(f"[{reviewer}] Missing final 'result' event in stream-json output.")

    structured = raw_result.get("structured_output")
    if not isinstance(structured, dict):
        raise RuntimeError(f"[{reviewer}] Missing structured_output in CLI response.")

    return {
        "reviewer": reviewer,
        "started_at_local": started_ts["local_iso"],
        "finished_at_local": finished_ts["local_iso"],
        "elapsed_s": elapsed_s,
        "cost_usd": float(raw_result.get("total_cost_usd", 0.0)),
        "num_turns": int(raw_result.get("num_turns", 0)),
        "tool_counts": parsed["tool_counts"],
        "total_tool_calls": parsed["total_tool_calls"],
        "permission_denials": raw_result.get("permission_denials", []),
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
                "total_tool_calls": r.get("total_tool_calls", 0),
                "tool_counts": r.get("tool_counts", {}),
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
        "--no-trace",
        action="store_true",
        help="Disable saving per-call input/output traces under traces/",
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

    run_started = now_timestamps()
    run_id = run_started["run_folder"]
    trace_run_dir: Path | None = None
    if not args.no_trace:
        trace_run_dir = repo_dir / "traces" / run_id
        trace_run_dir.mkdir(parents=True, exist_ok=True)

    print("Launching 3 read-only specialist reviewers in parallel (security, bugs, style)...")
    t_start = time.perf_counter()
    results: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=len(REVIEWERS)) as pool:
        future_map = {
            pool.submit(
                run_specialist,
                reviewer,
                repo_dir,
                schema_obj,
                schema_str,
                args.model,
                args.max_budget,
                trace_run_dir,
            ): reviewer
            for reviewer in REVIEWERS
        }
        for future in as_completed(future_map):
            res = future.result()
            results.append(res)
            print(
                f"  [done] {res['reviewer']:<8} | verdict={res['verdict']:<13} | "
                f"findings={len(res['findings'])} | tools={res['total_tool_calls']} | "
                f"{res['elapsed_s']:5.2f}s | ${res['cost_usd']:.4f}"
            )

    wall_clock_s = time.perf_counter() - t_start
    run_finished = now_timestamps()
    report = merge_and_gate(results, wall_clock_s)
    md_text = render_markdown_report(report)

    (repo_dir / "review-report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    (repo_dir / "review-report.md").write_text(md_text, encoding="utf-8")

    if trace_run_dir is not None:
        ordered_results = sorted(results, key=lambda r: REVIEWERS.index(r["reviewer"]))
        manifest = {
            "run_id": run_id,
            "started_at_local": run_started["local_iso"],
            "started_at_utc": run_started["utc_iso"],
            "started_display": run_started["local_display"],
            "finished_at_local": run_finished["local_iso"],
            "finished_at_utc": run_finished["utc_iso"],
            "finished_display": run_finished["local_display"],
            "model": args.model,
            "max_budget_usd": args.max_budget,
            "final_gate": report["final_gate"],
            "gate_reason": report["gate_reason"],
            "severity_counts": report["severity_counts"],
            "total_findings": report["total_findings"],
            "total_tool_calls": sum(r["total_tool_calls"] for r in ordered_results),
            "timing": report["timing"],
            "total_cost_usd": report["total_cost_usd"],
            "calls": [
                {
                    "reviewer": r["reviewer"],
                    "started_at_local": r["started_at_local"],
                    "finished_at_local": r["finished_at_local"],
                    "elapsed_s": r["elapsed_s"],
                    "num_turns": r["num_turns"],
                    "total_tool_calls": r["total_tool_calls"],
                    "tool_counts": r["tool_counts"],
                    "cost_usd": round(r["cost_usd"], 6),
                    "verdict": r["verdict"],
                    "findings_count": len(r["findings"]),
                }
                for r in ordered_results
            ],
        }
        (trace_run_dir / "run-manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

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
    if trace_run_dir is not None:
        print(f"TRACE SAVED      : traces/{run_id}/")
    print("=" * 68)

    if args.fail_on_block and report["final_gate"] == "BLOCK_PR":
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
