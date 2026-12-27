"""Project 1: Meeting Notes -> Clean JSON (Level 1 — One Request)

Cross-platform Python version (Windows, macOS, Linux) using only the Python
standard library + Claude Code CLI. Zero API keys are stored in code: the
Claude Code CLI automatically uses your local login or ANTHROPIC_API_KEY env var.

Usage:
    python extract_notes.py
    python extract_notes.py notes.txt
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path


def resolve_claude_bin() -> str:
    """Locate the Claude Code CLI executable across Windows, macOS, and Linux."""
    claude_bin = shutil.which("claude") or shutil.which("claude.cmd")
    if not claude_bin:
        raise FileNotFoundError(
            "Could not find 'claude' on PATH. Install Claude Code CLI first."
        )
    return claude_bin


def main() -> int:
    project_dir = Path(__file__).resolve().parent
    notes_path = Path(sys.argv[1]) if len(sys.argv) > 1 else project_dir / "notes.txt"
    schema_path = project_dir / "form.json"
    output_path = project_dir / "result.json"

    notes_text = notes_path.read_text(encoding="utf-8")
    schema_compact = json.dumps(json.loads(schema_path.read_text(encoding="utf-8")))

    cmd = [
        resolve_claude_bin(),
        "-p",
        "Extract action items and open questions from these notes.",
        "--model",
        "haiku",
        "--tools=",
        "--output-format",
        "json",
        "--json-schema",
        schema_compact,
    ]

    print(f"[STEP 1] Calling Claude Haiku (zero tools) on {notes_path.name}...")
    proc = subprocess.run(
        cmd,
        input=notes_text,
        text=True,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )

    if proc.returncode != 0:
        print("Claude CLI returned an error:", file=sys.stderr)
        print(proc.stderr or proc.stdout, file=sys.stderr)
        return proc.returncode

    output_path.write_text(proc.stdout, encoding="utf-8")
    result = json.loads(proc.stdout)
    structured = result.get("structured_output", {})

    print("\n--- ACTION ITEMS ---")
    for idx, item in enumerate(structured.get("actions", []), start=1):
        print(f"{idx}. [{item['owner']}] {item['task']} (Due: {item['due_date']})")

    print("\n--- OPEN QUESTIONS ---")
    for q in structured.get("open_questions", []):
        print(f"- {q}")

    cost = float(result.get("total_cost_usd", 0.0))
    print(f"\nSaved raw envelope to {output_path.name} | Total Cost: ${cost:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
