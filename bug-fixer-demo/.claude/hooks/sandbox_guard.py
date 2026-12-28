"""PreToolUse Sandbox Guard for Project 4 (Automated Bug Fixer).

Deterministic safety cage invoked by Claude Code before Edit/Write/Bash calls.
Exit code 0 -> ALLOW tool call.
Exit code 2 -> BLOCK tool call (stderr message is returned to Claude).

Wall 1 (File Boundary):
  - Only allows editing Python files inside src/.
  - Blocks tests/, .claude/, CLAUDE.md, .env, fixtures/, fix_bug.py, and path traversal.

Wall 2 (Command Boundary):
  - Strict allowlist: `python -m unittest ...`, `git status`, `git diff ...`.
  - Blocks shell chaining (&&, ;, ||, |, >, <, $(, backticks) and all other commands.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
FORBIDDEN_SHELL_PATTERNS = (
    ";",
    "&&",
    "||",
    "|",
    ">",
    "<",
    "`",
    "$(",
    "\n",
    "\r",
)
SAFE_ARG_RE = re.compile(r"^[A-Za-z0-9_./:-]+$")


def _log_audit(tool_name: str, decision: str, reason: str, target: str) -> None:
    log_path = os.environ.get("BUGFIX_HOOK_LOG")
    if not log_path:
        return
    try:
        entry = {
            "timestamp_utc": datetime.now(timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "tool_name": tool_name,
            "decision": decision,
            "reason": reason,
            "target": target,
        }
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _block(tool_name: str, reason: str, target: str) -> int:
    _log_audit(tool_name, "BLOCK", reason, target)
    sys.stderr.write(f"[SANDBOX BLOCK] {reason}\n")
    return 2


def _allow(tool_name: str, reason: str, target: str) -> int:
    _log_audit(tool_name, "ALLOW", reason, target)
    return 0


def check_write_tool(
    tool_name: str,
    tool_input: dict[str, Any],
    project_root: Path,
    cwd: Path,
) -> int:
    raw_path = (
        tool_input.get("file_path")
        or tool_input.get("path")
        or tool_input.get("notebook_path")
        or ""
    )
    if not isinstance(raw_path, str) or not raw_path.strip():
        return _block(tool_name, "Missing file_path in tool input.", "")

    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = cwd / candidate
    resolved = candidate.resolve()

    allowed_src = (project_root / "src").resolve()
    try:
        rel_to_src = resolved.relative_to(allowed_src)
    except ValueError:
        return _block(
            tool_name,
            f"Write denied outside src/: '{raw_path}'. Only Python files in src/ may be edited.",
            raw_path,
        )

    if resolved.suffix.lower() != ".py":
        return _block(
            tool_name,
            f"Write denied for non-Python file inside src/: '{rel_to_src.as_posix()}'.",
            rel_to_src.as_posix(),
        )

    rel_display = f"src/{rel_to_src.as_posix()}"
    return _allow(tool_name, f"Allowed edit inside {rel_display}.", rel_display)


def check_bash_tool(tool_input: dict[str, Any]) -> int:
    command = tool_input.get("command") or ""
    if not isinstance(command, str) or not command.strip():
        return _block("Bash", "Empty Bash command is not allowed.", "")

    cmd_str = command.strip()
    for pat in FORBIDDEN_SHELL_PATTERNS:
        if pat in cmd_str:
            return _block(
                "Bash",
                f"Shell chaining/redirection token '{pat}' is blocked by sandbox policy.",
                cmd_str,
            )

    try:
        tokens = shlex.split(cmd_str, posix=True)
    except ValueError as exc:
        return _block("Bash", f"Malformed command syntax: {exc}", cmd_str)

    if not tokens:
        return _block("Bash", "Empty command tokens.", cmd_str)

    # Validate every token is a simple safe argument (no globbing tricks or weird quotes)
    for tok in tokens:
        if not SAFE_ARG_RE.match(tok):
            return _block(
                "Bash",
                f"Disallowed characters in command token '{tok}'.",
                cmd_str,
            )

    exe = Path(tokens[0]).name.lower()
    if exe.endswith(".exe"):
        exe = exe[:-4]

    # Allowlist 1: python -m unittest ...
    if exe in {"python", "python3", "py"}:
        if len(tokens) >= 3 and tokens[1] == "-m" and tokens[2] == "unittest":
            return _allow("Bash", "Allowed unittest verification command.", cmd_str)
        return _block(
            "Bash",
            "Only 'python -m unittest ...' is allowed for Python execution.",
            cmd_str,
        )

    # Allowlist 2: read-only git status / git diff
    if exe == "git" and len(tokens) >= 2 and tokens[1] in {"status", "diff"}:
        return _allow("Bash", f"Allowed read-only git command ('git {tokens[1]}').", cmd_str)

    return _block(
        "Bash",
        f"Command '{cmd_str}' is not on the sandbox allowlist "
        "(allowed: 'python -m unittest ...', 'git status', 'git diff').",
        cmd_str,
    )


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return _block("Unknown", "Invalid JSON payload received by PreToolUse hook.", "")

    tool_name = str(payload.get("tool_name") or "")
    tool_input = payload.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        tool_input = {}

    project_root = Path(__file__).resolve().parents[2]
    cwd_raw = payload.get("cwd")
    cwd = Path(cwd_raw).resolve() if isinstance(cwd_raw, str) and cwd_raw.strip() else project_root

    if tool_name in WRITE_TOOLS:
        return check_write_tool(tool_name, tool_input, project_root, cwd)
    if tool_name == "Bash":
        return check_bash_tool(tool_input)

    return _allow(tool_name, "Read-only or non-guarded tool allowed.", "")


if __name__ == "__main__":
    raise SystemExit(main())
