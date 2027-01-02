# Changelog — Project 4: Automated Bug Fixer (`bug-fixer-demo`)

All notable changes to **Project 4 (Level 4: Sandboxed Agent)** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [1.2.0] - 2027-01-02

### Security Hardening (Community Red-Team Bundle)
Four real-world security gaps were identified in public discussion on X and patched the same afternoon:

- **Strict AST Import Allowlist** (credit: `@Exori_AI`):
  - Replaced the import denylist with an explicit allowlist (`__future__`, `math`, `decimal`, `typing`, `dataclasses`).
  - Added `getattr` to `FORBIDDEN_SRC_CALLS` and blocked dangerous dunder attributes (`__builtins__`, `__globals__`, `__subclasses__`, `__import__`, `__loader__`, `__spec__`).
  - Closes transitive standard-library bypasses such as `import logging; logging.sys...` monkey-patching `unittest`.
- **Process-Isolated Randomized Holdout Judge** (credit: `@Exori_AI`, `@yakshit022`):
  - Added `run_isolated_judge` to evaluate `src/billing.py` in a separate child process with a strict 15-second timeout.
  - Runs 14 randomized and edge-case holdout assertions outside the visible `unittest` runner, blocking both in-process runner tampering and hardcoded test-input memorization.
- **In-Memory Executed Test Count Gate** (credit: `@HeyDeepak_`):
  - Added `parse_unittest_count` and `evaluate_test_count_gate` to verify that the exact number of executed tests matches the pre-flight baseline.
- **Before/After Repository File Inventory** (credit: `@VyomKulsh26`):
  - Added `snapshot_repo_files` and `find_unexpected_files` to detect any unexpected or stray files created during an agent run.

### Testing
- Expanded `.claude/hooks/test_red_team_bypasses.py` to `10/10` passing tests.
- Full local verification at `$0.0000` AI cost: `10/10` sandbox guard + `10/10` red-team bypasses + `14/14` isolated holdout cases (`0` false positives).

*(Commit `36a8ce0`)*

---

## [1.1.0] - 2027-01-02

### Security
- Added a deterministic AST static gate (`scan_src_ast`) to inspect `src/*.py` for forbidden imports and dangerous builtins before running verification.
- Added `.claude/hooks/test_red_team_bypasses.py` with 6 adversarial bypass test cases (`$0.0000` AI cost).

*(Commit `4853b23`)*

---

## [1.0.0] - 2026-12-28

### Added
- Initial release of **Project 4: Automated Bug Fixer (Draft PR) — Level 4: Sandboxed Agent**.
- Implemented the 5-Wall Sandbox architecture:
  - **Wall 1 (File Boundary):** `PreToolUse` hook (`sandbox_guard.py`) allowing `Edit` only inside `src/*.py`.
  - **Wall 2 (Command Boundary):** `PreToolUse` Bash allowlist (`python -m unittest ...`, `git status`, `git diff`) blocking chaining, destructive commands, network tools, and inline Python execution.
  - **Wall 3 (Budget & Timeout):** `--max-budget-usd` and subprocess timeout enforcement.
  - **Wall 4 (Delivery Boundary):** Outputs `draft-pr.md` and `draft-pr.json` only (never auto-commits or auto-pushes).
  - **Wall 5 (Production CI/CD Isolation):** Ephemeral container blueprint with zero secrets and no outbound network.
- Added `fix_bug.py` orchestrator with `stream-json` NDJSON tracing, `hook-audit.jsonl`, SHA-256 protected file integrity verification, and `--reset`.
- Added `.claude/hooks/test_sandbox_guard.py` (`10/10` self-tests) and the 4-page handwritten pocket book (`pocket-book/`).

*(Commits `6f9d24c`, `be13531`)*
