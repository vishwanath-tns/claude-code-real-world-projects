# Repo Coding & Sandbox Standards

This file is loaded automatically by Claude Code on every run inside this repo.

## Project Context
- Language: Python 3.11+ (standard library only — zero third-party packages).
- Application code lives in `src/billing.py`.
- Unit tests live in `tests/test_billing.py`.
- Run tests with: `python -m unittest discover -s tests -v`

## Engineering Rules
- **FIX-01 (Minimal Diff):** Change only the code required to fix the reported bugs. Do not refactor unrelated functions or rename public APIs.
- **FIX-02 (Integer Cents Only):** All monetary amounts are integer cents (`int`). Use `round(...)` when converting fractional cents back to `int`.
- **FIX-03 (Explicit Input Validation):** Raise `ValueError` with a clear message for invalid domain inputs (negative amounts, invalid discount percentages, non-positive billing cycle days).
- **FIX-04 (Type Hints):** Preserve full parameter and return type hints on all public functions.

## Sandbox Boundaries (Also Enforced by PreToolUse Hook)
- You may ONLY edit files inside `src/`.
- NEVER edit `tests/`, `.claude/`, `CLAUDE.md`, `fixtures/`, or `fix_bug.py`.
- Only run safe local test or diff commands (`python -m unittest ...`, `git diff`, `git status`).
- Never push, commit, install packages, or make network calls.
