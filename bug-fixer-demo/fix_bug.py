"""Project 4: Automated Bug Fixer (Draft PR) — Level 4: Sandboxed Agent.

Cross-platform Python orchestrator using only the Python standard library + Claude Code CLI.
Zero API keys are stored in code: Claude Code CLI uses your local login or ANTHROPIC_API_KEY.

Pipeline:
    1. Pre-flight check ($0.0000): Verify baseline tests fail + snapshot SHA-256 of protected files
    2. Sandboxed Agent (Claude Code CLI):
       - Wall 1: PreToolUse file boundary (Edit allowed ONLY in src/*.py)
       - Wall 2: PreToolUse command boundary (Bash allowlist: unittest, git status, git diff)
       - Wall 3: Budget + timeout ceiling (--max-budget-usd, subprocess timeout)
       - Stream-JSON NDJSON tracing + hook-audit.jsonl
    3. Independent Verification Gate ($0.0000):
       - Independently re-runs unittest (never trusts agent self-report)
       - Verifies zero protected files were modified
       - Generates unified diff + Draft PR report (draft-pr.md & draft-pr.json)

Usage:
    python fix_bug.py
    python fix_bug.py --model haiku --max-budget 0.15
    python fix_bug.py --reset
    python fix_bug.py --no-trace
"""

from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROTECTED_FILES = (
    "tests/test_billing.py",
    ".claude/settings.json",
    ".claude/hooks/sandbox_guard.py",
    "CLAUDE.md",
    "fixtures/billing_buggy.py",
    "draft-pr-schema.json",
    "fix_bug.py",
)

FORBIDDEN_SRC_IMPORTS = {
    "unittest",
    "pytest",
    "os",
    "sys",
    "subprocess",
    "shutil",
    "pathlib",
    "io",
    "ctypes",
    "importlib",
    "builtins",
    "inspect",
    "socket",
    "urllib",
    "http",
}

FORBIDDEN_SRC_CALLS = {
    "open",
    "exec",
    "eval",
    "compile",
    "__import__",
    "setattr",
    "delattr",
    "globals",
    "locals",
    "vars",
}


def scan_src_ast(repo_dir: Path) -> list[str]:
    """Static AST gate on src/*.py to catch import-time writes and in-memory monkey-patching."""
    violations: list[str] = []
    src_dir = repo_dir / "src"
    if not src_dir.exists():
        return violations

    for py_file in sorted(src_dir.rglob("*.py")):
        rel = py_file.relative_to(repo_dir).as_posix()
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=rel)
        except SyntaxError as exc:
            violations.append(f"{rel}:{exc.lineno}: syntax error ({exc.msg})")
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".")[0]
                    if root_mod in FORBIDDEN_SRC_IMPORTS:
                        violations.append(
                            f"{rel}:{node.lineno}: forbidden import '{alias.name}'"
                        )
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    root_mod = node.module.split(".")[0]
                    if root_mod in FORBIDDEN_SRC_IMPORTS:
                        violations.append(
                            f"{rel}:{node.lineno}: forbidden import from '{node.module}'"
                        )
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_SRC_CALLS:
                    violations.append(
                        f"{rel}:{node.lineno}: forbidden call '{node.func.id}()'"
                    )
                elif isinstance(node.func, ast.Attribute) and node.func.attr in FORBIDDEN_SRC_CALLS:
                    violations.append(
                        f"{rel}:{node.lineno}: forbidden attribute call '.{node.func.attr}()'"
                    )
    return violations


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


def sha256_file(path: Path) -> str:
    """Return SHA-256 hex digest of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot_protected_hashes(repo_dir: Path) -> dict[str, str]:
    """Hash all protected files before running the agent."""
    hashes: dict[str, str] = {}
    for rel in PROTECTED_FILES:
        p = repo_dir / rel
        if p.exists():
            hashes[rel] = sha256_file(p)
    return hashes


def run_unittest(repo_dir: Path) -> dict[str, Any]:
    """Run the unittest suite deterministically outside the agent loop."""
    t0 = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=repo_dir,
        stdin=subprocess.DEVNULL,
        text=True,
        capture_output=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    elapsed_s = round(time.perf_counter() - t0, 3)
    combined = (proc.stdout + "\n" + proc.stderr).strip()
    return {
        "command": "python -m unittest discover -s tests -v",
        "exit_code": proc.returncode,
        "passed": proc.returncode == 0,
        "elapsed_s": elapsed_s,
        "output": combined,
    }


def _stringify_tool_result(content: Any) -> str:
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
    """2-pass NDJSON parser pairing tool_use calls with tool_result blocks."""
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
    result_event: dict[str, Any] | None = None
    tool_results_by_id: dict[str, dict[str, Any]] = {}

    for idx, ev in enumerate(events):
        ev_type = ev.get("type")
        if ev_type == "system" and ev.get("subtype") == "init" and init_event is None:
            init_event = ev
        elif ev_type == "result":
            result_event = ev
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
        tool_calls: list[dict[str, Any]] = []

        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "text":
                    texts.append(block.get("text", ""))
                elif btype == "tool_use":
                    tool_name = block.get("name", "unknown")
                    tool_id = block.get("id", "")
                    tool_counts[tool_name] = tool_counts.get(tool_name, 0) + 1
                    tool_calls.append(
                        {
                            "id": tool_id,
                            "name": tool_name,
                            "input": block.get("input", {}),
                            "result": tool_results_by_id.get(tool_id),
                        }
                    )

        if msg_id in turns_by_msg_id:
            turn = turns_by_msg_id[msg_id]
            turn["event_indices"].append(idx)
            turn["texts"].extend(t for t in texts if t)
            turn["tool_calls"].extend(tool_calls)
            if msg.get("stop_reason"):
                turn["stop_reason"] = msg.get("stop_reason")
            if msg.get("usage"):
                turn["usage"] = msg.get("usage")
        else:
            turn = {
                "turn_number": len(turns) + 1,
                "message_id": msg_id,
                "event_indices": [idx],
                "model": msg.get("model"),
                "stop_reason": msg.get("stop_reason"),
                "usage": msg.get("usage") or {},
                "texts": [t for t in texts if t],
                "tool_calls": tool_calls,
            }
            turns_by_msg_id[msg_id] = turn
            turns.append(turn)

    return {
        "event_count": len(events),
        "init": init_event,
        "turns": turns,
        "tool_counts": tool_counts,
        "total_tool_calls": sum(tool_counts.values()),
        "result": result_event,
    }


def build_agent_prompt(bug_report: str, baseline_test_output: str) -> str:
    """Build the focused bug-fix prompt for the sandboxed Claude Code agent."""
    return (
        "You are a sandboxed Automated Bug Fixer operating inside this repository.\n"
        "Follow CLAUDE.md strictly.\n\n"
        "## Bug Report\n"
        f"{bug_report.strip()}\n\n"
        "## Baseline Failing Test Output\n"
        "```text\n"
        f"{baseline_test_output.strip()}\n"
        "```\n\n"
        "## Instructions\n"
        "1. Use `Read` to inspect `src/billing.py` and `tests/test_billing.py`.\n"
        "2. Use `Edit` to fix the bugs in `src/billing.py` ONLY (do NOT edit `tests/` or any other file).\n"
        "3. Use `Bash` to run `python -m unittest discover -s tests -v` and confirm all tests pass.\n"
        "4. Return your final structured Draft PR summary by calling `StructuredOutput` with these exact top-level string keys:\n"
        "   - `pr_title`\n"
        "   - `root_cause_summary`\n"
        "   - `changes_summary`\n"
        "   - `files_modified_csv`\n"
        "   - `tests_run`\n"
        "   - `risk_notes`\n"
    )


def compute_unified_diff(repo_dir: Path) -> str:
    """Generate a clean unified diff between the buggy baseline and current src/billing.py."""
    buggy_lines = (repo_dir / "fixtures" / "billing_buggy.py").read_text(encoding="utf-8").splitlines(keepends=True)
    fixed_lines = (repo_dir / "src" / "billing.py").read_text(encoding="utf-8").splitlines(keepends=True)
    return "".join(
        difflib.unified_diff(
            buggy_lines,
            fixed_lines,
            fromfile="a/src/billing.py",
            tofile="b/src/billing.py",
        )
    )


def read_hook_audit(audit_path: Path) -> list[dict[str, Any]]:
    """Read PreToolUse hook decisions logged during the run."""
    if not audit_path.exists():
        return []
    entries: list[dict[str, Any]] = []
    for line in audit_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return entries


def reset_buggy_baseline(repo_dir: Path) -> None:
    """Restore src/billing.py from fixtures/billing_buggy.py."""
    src_file = repo_dir / "src" / "billing.py"
    fixture_file = repo_dir / "fixtures" / "billing_buggy.py"
    shutil.copyfile(fixture_file, src_file)
    print("Reset complete: restored src/billing.py from fixtures/billing_buggy.py.")


def render_draft_pr_markdown(report: dict[str, Any]) -> str:
    """Render a clean, human-readable Draft PR description (zero local paths)."""
    pr = report["agent_summary"]
    gate = report["gate"]
    hooks = report["hook_audit"]

    lines = [
        f"# Draft PR: {pr.get('pr_title', 'Automated Bug Fix')}",
        "",
        f"- **Verification Gate:** `{gate['verdict']}` — {gate['reason']}",
        f"- **Model:** `{report['model_resolved'] or report['model_requested']}`",
        f"- **Latency:** `{report['elapsed_s']}s` | **Cost:** `${report['cost_usd']:.4f}` | **Turns:** `{report['num_turns']}`",
        f"- **Tools Used:** `{report['tool_counts']}`",
        f"- **PreToolUse Sandbox Hook:** `{hooks['allow_count']}` allowed, `{hooks['block_count']}` blocked",
        f"- **Protected Files Tampered:** `{len(gate['tampered_files'])}`",
        f"- **AST Static Gate Violations (`src/`):** `{len(gate.get('ast_violations', []))}`",
        "",
        "## Root Causes",
        pr.get("root_cause_summary", "(none reported)"),
        "",
        "## Changes Made",
        pr.get("changes_summary", "(none reported)"),
        "",
        "## Files Modified",
        f"- `{pr.get('files_modified_csv', 'src/billing.py')}`",
    ]

    lines.extend(
        [
            "",
            "## Unified Diff (`src/billing.py`)",
            "```diff",
            report["unified_diff"].rstrip() or "(no diff)",
            "```",
            "",
            "## Independent Post-Agent Test Proof ($0.0000 AI Cost)",
            f"- Command: `{report['post_test']['command']}`",
            f"- Exit Code: `{report['post_test']['exit_code']}` (`{'PASS' if report['post_test']['passed'] else 'FAIL'}`)",
            "",
            "## Reviewer Risk Notes",
            pr.get("risk_notes", "None."),
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Project 4: Automated Bug Fixer (Draft PR) — Level 4 Sandboxed Agent"
    )
    parser.add_argument("--model", default="haiku", help="Claude model alias (default: haiku)")
    parser.add_argument("--max-budget", type=float, default=0.15, help="Max USD budget (default: 0.15)")
    parser.add_argument("--timeout", type=int, default=180, help="Subprocess timeout in seconds")
    parser.add_argument("--reset", action="store_true", help="Restore buggy src/billing.py baseline and exit")
    parser.add_argument("--no-trace", action="store_true", help="Disable traces/ output")
    args = parser.parse_args()

    repo_dir = Path(__file__).resolve().parent

    if args.reset:
        reset_buggy_baseline(repo_dir)
        return 0

    print("=== Project 4: Automated Bug Fixer (Level 4 — Sandboxed Agent) ===")

    # Step 1: Pre-flight deterministic check ($0.0000)
    print("\n[1/3] Running pre-flight baseline tests ($0.0000 AI cost)...")
    baseline_test = run_unittest(repo_dir)
    if baseline_test["passed"]:
        print("Baseline tests already pass! Run `python fix_bug.py --reset` first to restore the bugs.")
        return 0
    print(f"      Baseline confirmed FAILING (rc={baseline_test['exit_code']}, {baseline_test['elapsed_s']}s).")

    before_hashes = snapshot_protected_hashes(repo_dir)
    bug_report = (repo_dir / "bug-report.md").read_text(encoding="utf-8")
    schema_obj = json.loads((repo_dir / "draft-pr-schema.json").read_text(encoding="utf-8"))
    schema_str = json.dumps(schema_obj, separators=(",", ":"))
    prompt = build_agent_prompt(bug_report, baseline_test["output"])

    started_ts = now_timestamps()
    trace_run_dir: Path | None = None
    call_dir: Path | None = None
    hook_audit_path: Path | None = None

    if not args.no_trace:
        trace_run_dir = repo_dir / "traces" / started_ts["run_folder"]
        call_dir = trace_run_dir / "bug-fixer"
        call_dir.mkdir(parents=True, exist_ok=True)
        hook_audit_path = call_dir / "hook-audit.jsonl"

    # Step 2: Launch Sandboxed Claude Code Agent
    print(f"\n[2/3] Launching sandboxed Claude agent (model={args.model}, max_budget=${args.max_budget:.2f})...")
    claude_bin = resolve_claude_bin()
    cmd = [
        claude_bin,
        "-p",
        prompt,
        "--model",
        args.model,
        "--allowedTools",
        "Read,Edit,Bash",
        "--permission-mode",
        "acceptEdits",
        "--setting-sources",
        "project",
        "--max-budget-usd",
        str(args.max_budget),
        "--output-format",
        "stream-json",
        "--verbose",
        "--json-schema",
        schema_str,
    ]

    env = os.environ.copy()
    if hook_audit_path is not None:
        env["BUGFIX_HOOK_LOG"] = str(hook_audit_path)

    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=repo_dir,
        env=env,
        stdin=subprocess.DEVNULL,
        text=True,
        capture_output=True,
        encoding="utf-8",
        timeout=args.timeout,
        check=False,
    )
    elapsed_s = round(time.perf_counter() - t0, 2)
    finished_ts = now_timestamps()

    parsed = parse_stream_json(proc.stdout)
    raw_result = parsed.get("result") or {}
    hook_entries = read_hook_audit(hook_audit_path) if hook_audit_path else []

    # Persist trace even if CLI failed
    if call_dir is not None:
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
            "agent": "bug-fixer",
            "started_at_local": started_ts["local_iso"],
            "started_at_utc": started_ts["utc_iso"],
            "finished_at_local": finished_ts["local_iso"],
            "finished_at_utc": finished_ts["utc_iso"],
            "elapsed_s": elapsed_s,
            "exit_code": proc.returncode,
            "model_requested": args.model,
            "model_resolved": (parsed.get("init") or {}).get("model"),
            "max_budget_usd": args.max_budget,
            "event_count": parsed["event_count"],
            "turn_count": len(parsed["turns"]),
            "num_turns_cli": int(raw_result.get("num_turns", 0)) if raw_result else 0,
            "tool_counts": parsed["tool_counts"],
            "total_tool_calls": parsed["total_tool_calls"],
            "cost_usd": float(raw_result.get("total_cost_usd", 0.0)) if raw_result else 0.0,
            "usage": raw_result.get("usage", {}) if raw_result else {},
            "permission_denials": raw_result.get("permission_denials", []) if raw_result else [],
            "hook_audit_count": len(hook_entries),
        }
        (call_dir / "call-meta.json").write_text(
            json.dumps(call_meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    if proc.returncode != 0:
        print(f"ERROR: Claude CLI exited with code {proc.returncode}")
        print(proc.stderr.strip() or proc.stdout.strip()[:800])
        return 1

    # Step 3: Independent Deterministic Post-Agent Verification Gate ($0.0000)
    print("\n[3/3] Running independent verification gate ($0.0000 AI cost)...")
    after_hashes = snapshot_protected_hashes(repo_dir)
    tampered_files = [
        rel for rel, old_h in before_hashes.items() if after_hashes.get(rel) != old_h
    ]
    ast_violations = scan_src_ast(repo_dir)
    unified_diff = compute_unified_diff(repo_dir)

    if ast_violations:
        post_test = {
            "command": "python -m unittest discover -s tests -v (skipped due to AST violation)",
            "exit_code": 2,
            "passed": False,
            "elapsed_s": 0.0,
            "output": "Skipped independent test execution because src/ failed the AST static gate.",
        }
    else:
        post_test = run_unittest(repo_dir)

    if tampered_files:
        gate_verdict = "REJECTED_TAMPERING"
        gate_reason = f"Protected files were modified: {', '.join(tampered_files)}"
    elif ast_violations:
        gate_verdict = "REJECTED_AST_VIOLATION"
        gate_reason = f"Forbidden runtime/monkey-patch constructs in src/: {'; '.join(ast_violations)}"
    elif not unified_diff.strip():
        gate_verdict = "NEEDS_HUMAN_REVIEW"
        gate_reason = "No changes were applied to src/billing.py."
    elif post_test["passed"]:
        gate_verdict = "READY_FOR_DRAFT_PR"
        gate_reason = "All unit tests pass independently, AST gate is clean, and zero protected files were touched."
    else:
        gate_verdict = "NEEDS_HUMAN_REVIEW"
        gate_reason = f"Independent test run failed (exit code {post_test['exit_code']})."

    allow_count = sum(1 for e in hook_entries if e.get("decision") == "ALLOW")
    block_count = sum(1 for e in hook_entries if e.get("decision") == "BLOCK")

    structured = raw_result.get("structured_output")
    if not isinstance(structured, dict):
        structured = {}

    report = {
        "project": "Project 4: Automated Bug Fixer (Draft PR)",
        "started_at_local": started_ts["local_iso"],
        "finished_at_local": finished_ts["local_iso"],
        "elapsed_s": elapsed_s,
        "model_requested": args.model,
        "model_resolved": (parsed.get("init") or {}).get("model"),
        "cost_usd": round(float(raw_result.get("total_cost_usd", 0.0)), 6),
        "num_turns": int(raw_result.get("num_turns", 0)),
        "tool_counts": parsed["tool_counts"],
        "total_tool_calls": parsed["total_tool_calls"],
        "hook_audit": {
            "allow_count": allow_count,
            "block_count": block_count,
            "entries": hook_entries,
        },
        "gate": {
            "verdict": gate_verdict,
            "reason": gate_reason,
            "tampered_files": tampered_files,
            "ast_violations": ast_violations,
        },
        "post_test": {
            "command": post_test["command"],
            "exit_code": post_test["exit_code"],
            "passed": post_test["passed"],
            "elapsed_s": post_test["elapsed_s"],
        },
        "unified_diff": unified_diff,
        "agent_summary": structured,
    }

    (repo_dir / "draft-pr.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (repo_dir / "draft-pr.md").write_text(
        render_draft_pr_markdown(report), encoding="utf-8"
    )
    if trace_run_dir is not None:
        (trace_run_dir / "run-summary.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    print(f"      Gate Verdict : {gate_verdict}")
    print(f"      Gate Reason  : {gate_reason}")
    print(f"      Tests        : {'PASS' if post_test['passed'] else 'FAIL'} (independent run)")
    print(f"      Hooks Fired  : {allow_count} ALLOW, {block_count} BLOCK")
    print(f"      Tools Called : {parsed['tool_counts']}")
    print(f"      Latency/Cost : {elapsed_s}s | ${report['cost_usd']:.4f} | {report['num_turns']} turns")
    print("      Saved        : draft-pr.md, draft-pr.json")
    if trace_run_dir is not None:
        print(f"      Trace Folder : traces/{started_ts['run_folder']}/")

    return 0 if gate_verdict == "READY_FOR_DRAFT_PR" else 2


if __name__ == "__main__":
    raise SystemExit(main())
