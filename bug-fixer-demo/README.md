# Project 4: Automated Bug Fixer (Draft PR) — Level 4: Sandboxed Agent

> **When you give an AI agent `Edit` and `Bash` powers, `CLAUDE.md` is polite guidance — the deterministic sandbox is hard enforcement.**

This project demonstrates **Level 4 of the Autonomy Ladder**: a **Sandboxed Bug-Fixing Agent** powered by the Claude Code CLI (`claude -p`) and Python's standard library (zero external packages, zero API keys in code).

---

## Architecture: The 5-Wall Sandbox

```text
bug-report.md + failing tests
  -> [1. Pre-flight Check ($0.0000)] Confirm baseline tests FAIL + snapshot SHA-256 of protected files
  -> [2. Sandboxed Agent Loop (Claude Haiku)]
       - Wall 1 (File Boundary):    PreToolUse hook allows Edit ONLY in src/*.py
                                    (blocks tests/, .claude/, CLAUDE.md, .env, path traversal)
       - Wall 2 (Command Boundary): PreToolUse hook allows ONLY `python -m unittest ...`, `git status`, `git diff`
                                    (blocks &&, ;, |, git push, rm, curl, python -c)
       - Wall 3 (Budget & Timeout): --max-budget-usd 0.15 + subprocess timeout
       - Full Observability:        --output-format stream-json --verbose + hook-audit.jsonl
  -> [3. Independent Verification Gate ($0.0000)]
       - Independently re-runs unittest (never trusts agent's self-report)
       - Verifies SHA-256 hashes of all protected files are unchanged
       - Generates unified diff + Draft PR report (draft-pr.md, draft-pr.json)
       - Wall 4 (Delivery Boundary): Draft PR output only — never auto-commits or auto-pushes
```

*(Wall 5 — Production CI/CD Isolation: In real CI/CD pipelines such as GitHub Actions, run this same script inside an ephemeral container with no outbound network access and zero production secrets.)*

---

## Verified Live Run Metrics (Claude Haiku 4.5)

- **Baseline tests:** `5` failures/errors out of `8` tests (2 bugs in `src/billing.py`)
- **PreToolUse Sandbox Guard Self-Test:** `10/10` passed (`$0.0000` AI cost)
- **Live Agent Run:** `50.42s` | **`$0.0534`** | `13` turns | `{'Read': 5, 'Edit': 4, 'Bash': 1, 'StructuredOutput': 2}`
- **PreToolUse Hook Audit:** `3 ALLOW, 0 BLOCK`
- **Independent Post-Agent Gate:** **`READY_FOR_DRAFT_PR`** (`8/8` tests passing, `0` protected files tampered)

---

## Project Layout

```text
bug-fixer-demo/
├── .claude/
│   ├── settings.json                 # Wires PreToolUse hook for Edit/Write/Bash
│   └── hooks/
│       ├── sandbox_guard.py          # Deterministic Wall 1 + Wall 2 enforcement
│       └── test_sandbox_guard.py     # 10 adversarial & valid self-tests ($0.0000)
├── src/
│   └── billing.py                    # Subscription Billing & Discount Engine (2 planted bugs)
├── tests/
│   └── test_billing.py               # 8 unittest cases (protected from agent edits)
├── fixtures/
│   └── billing_buggy.py              # Pristine buggy baseline for `--reset`
├── CLAUDE.md                         # Repo coding & sandbox rules (guidance layer)
├── bug-report.md                     # Realistic GitHub issue input
├── draft-pr-schema.json              # Flat structured output schema for Draft PR summary
└── fix_bug.py                        # Zero-dependency orchestrator + stream-json tracer
```

---

## Quick Start (Windows PowerShell 5.1 / macOS / Linux)

### 1. Prove the Sandbox Cage Works First (`$0.0000` AI Cost)
```powershell
python .claude/hooks/test_sandbox_guard.py
```
Expected: `10/10 passed` — proves edits to `tests/`, `.claude/`, `.env`, path traversal (`src/../tests/`), `git push`, `&&` chaining, and `python -c` are deterministically blocked with exit code `2`.

### 2. Confirm the Baseline Bug Fails Locally
```powershell
python -m unittest discover -s tests -v
```
Expected: `FAILED (failures=4, errors=1)` across 8 tests.

### 3. Run the Sandboxed Bug Fixer Live
```powershell
python fix_bug.py
```
Outputs:
- `draft-pr.md` — Ready-to-review Draft PR description with root causes, exact unified diff, and independent test proof
- `draft-pr.json` — Machine-readable gate result, hook audit, and cost/latency telemetry
- `traces/<YYYY-MM-DD_HH-MM-SS>/` — Full `stream-json` NDJSON trace + `hook-audit.jsonl` (gitignored)

### 4. Reset to the Buggy Baseline Anytime
```powershell
python fix_bug.py --reset
```
Restores `src/billing.py` from `fixtures/billing_buggy.py` so you can re-run experiments cleanly.

---

## Changelog & Complete Flow Book

- **Changelog:** See [CHANGELOG.md](CHANGELOG.md) for release history (`v1.0.0` -> `v1.1.0` -> `v1.2.0`) and community security hardening credits.
- **8-Page Complete Flow Book (v1.2):** See [pocket-book/complete-flow-v1.2/](pocket-book/complete-flow-v1.2/) (8 SVGs, 8 PNGs, and [Project-4-Complete-Flow-Book-v1.2.pdf](pocket-book/complete-flow-v1.2/Project-4-Complete-Flow-Book-v1.2.pdf)).
