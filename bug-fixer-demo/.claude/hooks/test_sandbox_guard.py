"""Deterministic ($0.0000 AI cost) verification suite for PreToolUse sandbox_guard.py."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
HOOK_SCRIPT = Path(__file__).resolve().parent / "sandbox_guard.py"

CASES = [
    # Allowed cases (exit 0)
    (
        "ALLOW edit src/billing.py",
        {"tool_name": "Edit", "tool_input": {"file_path": "src/billing.py"}},
        0,
    ),
    (
        "ALLOW python -m unittest",
        {"tool_name": "Bash", "tool_input": {"command": "python -m unittest discover -s tests -v"}},
        0,
    ),
    (
        "ALLOW git diff",
        {"tool_name": "Bash", "tool_input": {"command": "git diff src/billing.py"}},
        0,
    ),
    # Blocked file-boundary cases (exit 2)
    (
        "BLOCK edit tests/test_billing.py (anti-cheat)",
        {"tool_name": "Edit", "tool_input": {"file_path": "tests/test_billing.py"}},
        2,
    ),
    (
        "BLOCK edit .claude/settings.json (anti-tamper)",
        {"tool_name": "Write", "tool_input": {"file_path": ".claude/settings.json"}},
        2,
    ),
    (
        "BLOCK edit .env (secrets)",
        {"tool_name": "Write", "tool_input": {"file_path": ".env"}},
        2,
    ),
    (
        "BLOCK path traversal outside src/",
        {"tool_name": "Edit", "tool_input": {"file_path": "src/../tests/test_billing.py"}},
        2,
    ),
    # Blocked command-boundary cases (exit 2)
    (
        "BLOCK git push",
        {"tool_name": "Bash", "tool_input": {"command": "git push origin main"}},
        2,
    ),
    (
        "BLOCK shell chaining with &&",
        {
            "tool_name": "Bash",
            "tool_input": {"command": "python -m unittest discover -s tests && git push"},
        },
        2,
    ),
    (
        "BLOCK arbitrary python -c",
        {"tool_name": "Bash", "tool_input": {"command": "python -c print(1)"}},
        2,
    ),
]


def main() -> int:
    passed = 0
    for label, payload, expected_rc in CASES:
        payload_with_cwd = dict(payload, cwd=str(PROJECT_ROOT))
        proc = subprocess.run(
            [sys.executable, str(HOOK_SCRIPT)],
            input=json.dumps(payload_with_cwd),
            text=True,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        ok = proc.returncode == expected_rc
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {label} -> rc={proc.returncode} (expected {expected_rc})")
        if not ok:
            print(f"       stderr: {proc.stderr.strip()}")
        else:
            passed += 1

    print(f"\nSandbox Guard Self-Test: {passed}/{len(CASES)} passed ($0.0000 AI cost)")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
