# Changelog

All notable changes to **Claude Code Real-World Projects** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and uses semantic versioning for major project milestones.

---

## [1.2.0] - 2027-01-02

### Security Hardening — Project 4 (`bug-fixer-demo` v1.2)
Community red-teaming on X surfaced four real security gaps in one afternoon. All four were patched, verified with automated red-team tests, and merged at `$0.0000` AI cost:

- **Strict AST Import Allowlist** (credit: `@Exori_AI`): Replaced the import denylist with an explicit allowlist (`__future__`, `math`, `decimal`, `typing`, `dataclasses`) and blocked `getattr` plus dangerous dunder attributes (`__builtins__`, `__globals__`, `__subclasses__`, `__import__`, `__loader__`, `__spec__`), closing transitive stdlib leaks such as `logging.sys` monkey-patching.
- **Process-Isolated Randomized Holdout Judge** (credit: `@Exori_AI`, `@yakshit022`): Added `run_isolated_judge` to execute `src/billing.py` in a separate worker subprocess with a 15-second wall-clock timeout and 14 randomized/edge-case holdout assertions, preventing in-process test-runner tampering and hardcoded test memorization.
- **In-Memory Executed Test Count Gate** (credit: `@HeyDeepak_`): Added `parse_unittest_count` and `evaluate_test_count_gate` to compare the exact number of executed tests before and after the agent run, preventing silent test-drop or fake-green passes.
- **Before/After Repository File Inventory** (credit: `@VyomKulsh26`): Added `snapshot_repo_files` and `find_unexpected_files` to catch any untracked or stray files dropped outside `src/*.py`.
- **Expanded Red-Team Test Suite**: Grew `bug-fixer-demo/.claude/hooks/test_red_team_bypasses.py` to `10/10` passing tests (`10/10` sandbox guard + `10/10` red-team bypasses + `14/14` isolated holdouts, `0` false positives).

*(Commit `36a8ce0` — see [`bug-fixer-demo/CHANGELOG.md`](bug-fixer-demo/CHANGELOG.md) for full Project 4 release notes.)*

---

## [1.1.0] - 2027-01-02

### Added — Project 4 (`bug-fixer-demo` v1.1)
- Added a deterministic AST static analysis gate (`scan_src_ast`) on `src/*.py` to block sneaky code-level escapes inside allowed source files.
- Added `bug-fixer-demo/.claude/hooks/test_red_team_bypasses.py` with 6 initial adversarial bypass tests (`$0.0000` AI cost).

*(Commit `4853b23`)*

---

## [1.0.0] - 2026-12-28

### Added — Project 4 (`bug-fixer-demo` v1.0)
- Added **Project 4: Automated Bug Fixer (Draft PR) — Level 4: Sandboxed Agent** (`bug-fixer-demo/`) featuring the 5-Wall Sandbox (`PreToolUse` file boundary + command allowlist, budget/timeout cap, Draft PR-only delivery, and CI isolation blueprint).
- Added `fix_bug.py` zero-dependency orchestrator with `stream-json` NDJSON trace capture, `hook-audit.jsonl`, SHA-256 protected file verification, and `--reset` support.
- Added `bug-fixer-demo/.claude/hooks/test_sandbox_guard.py` (`10/10` adversarial and valid self-tests).
- Added 4-page handwritten pocket book (`bug-fixer-demo/pocket-book/`).

### Added — Project 3 (`pr-review-demo` Enhancements)
- Added `stream-json` trace capture, a 3-pane Trace Inspector GUI, and a 4-page pocket guide.
- Upgraded Project 3's pocket book to a 6-page GitHub code walkthrough and added a 6-page `review_pr.py` orchestrator walkthrough pocket book.

*(Commits `500eb6c`, `0fe7f6d`, `3ef7be9`, `6f9d24c`, `be13531`)*

---

## [0.3.0] - 2026-12-27

### Added — Project 3 (`pr-review-demo`)
- Added **Project 3: Automated PR Code Review — Level 3: Parallel Subagents** (`pr-review-demo/`) using read-only specialist subagents, `CLAUDE.md` repository standards, and a 5-page pocket book.

*(Commit `cbc0c52`)*

---

## [0.2.0] - 2026-12-27

### Added — Projects 1 & 2 Cross-Platform Python & Pocket Books
- Added cross-platform Python standard-library implementations for Project 1 (`meeting-notes-demo/`) and Project 2 (`support-triage-demo/`) with zero external packages and zero API keys in code.
- Added 4-page handwritten pocket books and detailed step-by-step READMEs for Projects 1 and 2.

*(Commits `557502b`, `fe1912f`, `a85b641`)*

---

## [0.1.0] - 2026-12-27

### Added — Initial Release
- Initial repository setup with **Project 1: Meeting Notes -> Clean JSON** (`meeting-notes-demo/`, Level 1) and **Project 2: Support Ticket Triage & Refund Check** (`support-triage-demo/`, Level 2).

*(Commit `8d22bb8`)*
