# Project 3: Automated PR Code Review (Level 3 — Parallel Read-Only Subagents + `CLAUDE.md`)

> **Why Level 3?** This is the exact point in the autonomy ladder where **`CLAUDE.md` becomes essential**. Unlike Projects 1 & 2 (small standalone inputs with `--tools=""`), Project 3 reads real repository code and enforces team-specific coding & security standards using **3 parallel read-only specialist reviewers** plus a **deterministic `$0.0000` Python merge gate**.

---

## Architecture at a Glance

```text
  Repository Inputs
  ├── CLAUDE.md          (team standards with Rule IDs: SEC-*, BUG-*, STYLE-*)
  ├── user_service.py    (existing baseline code showing the repo's safe pattern)
  └── pr.diff            (messy PR diff to review)
            │
            ▼   (3 parallel processes via ThreadPoolExecutor)
  ┌─────────────────────┬─────────────────────┬─────────────────────┐
  │ Security Reviewer   │ Bug/Logic Reviewer  │ Style Reviewer      │
  │ Model: Haiku        │ Model: Haiku        │ Model: Haiku        │
  │ Tools: Read/Grep/   │ Tools: Read/Grep/   │ Tools: Read/Grep/   │
  │   Glob ONLY         │   Glob ONLY         │   Glob ONLY         │
  │ Disallowed:         │ Disallowed:         │ Disallowed:         │
  │   Edit,Write,Bash   │   Edit,Write,Bash   │   Edit,Write,Bash   │
  │ Scope: SEC-01..02   │ Scope: BUG-01..03   │ Scope: STYLE-01..02 │
  └──────────┬──────────┴──────────┬──────────┴──────────┬──────────┘
             └─────────────────────┼─────────────────────┘
                                   ▼
         Deterministic Python Merger & Policy Gate ($0.0000)
         • Enforces severity ceiling (style capped at MEDIUM — never blocks PR)
         • Sorts findings: CRITICAL → HIGH → MEDIUM → LOW
         • Computes merge gate: BLOCK_PR / NEEDS_CHANGES / APPROVE
         • Measures parallel wall-clock time vs sequential sum + exact $ cost
                                   │
                                   ▼
         review-report.md  +  review-report.json
```

---

## Why `CLAUDE.md` Finally Matters Here (And Not in Projects 1–2)

- **Projects 1 & 2:** Claude processed a 6-line transcript or 1 customer email with `--tools=""`. There was no codebase to explore, so `CLAUDE.md` would only add extra tokens.
- **Project 3:** Claude reads real files (`pr.diff` and `user_service.py`). Without `CLAUDE.md`, an AI reviewer gives generic advice. With `CLAUDE.md` in the folder root, Claude Code loads your team's numbered rules (`SEC-01`, `BUG-01`, `STYLE-01`) automatically on every run and cites exact Rule IDs plus your existing safe pattern (`get_user_by_id()`).

---

## Files in This Folder

| File | Purpose |
|---|---|
| [`CLAUDE.md`](CLAUDE.md) | Repo coding & security rules with numbered Rule IDs (`SEC-*`, `BUG-*`, `STYLE-*`) |
| [`user_service.py`](user_service.py) | Clean baseline repo module (`get_user_by_id()`) used as context by reviewers |
| [`pr.diff`](pr.diff) | Sample messy PR diff with intentional security, runtime-bug, and style flaws |
| [`review-schema.json`](review-schema.json) | Shared strict JSON Schema enforced on all 3 specialist reviewers |
| [`reviewers/security.md`](reviewers/security.md) | Security specialist prompt (strictly `SEC-*` rules) |
| [`reviewers/bugs.md`](reviewers/bugs.md) | Bug & logic specialist prompt (strictly `BUG-*` rules) |
| [`reviewers/style.md`](reviewers/style.md) | Style & maintainability specialist prompt (strictly `STYLE-*` rules, `MEDIUM`/`LOW` only) |
| [`review_pr.py`](review_pr.py) | Cross-platform Python stdlib orchestrator (parallel runner, `stream-json` tracing, deterministic merger) |
| [`trace_viewer.py`](trace_viewer.py) | Zero-dependency local 3-pane GUI to inspect every Claude CLI turn, tool call, token cache, and raw JSON |
| [`review-report.md`](review-report.md) | Verified output from live run (GitHub-ready PR review comment) |
| [`review-report.json`](review-report.json) | Structured JSON receipt from live run |
| [`pocket-book/`](pocket-book/) | 6-page Handwritten Code Walkthrough Pocket Book (`1200x1500` PNGs) |
| [`trace-inspector-book/`](trace-inspector-book/) | 4-page Trace Inspector Pocket Guide (`1200x1500` PNGs) |
| [`orchestrator-book/`](orchestrator-book/) | 6-page `review_pr.py` Orchestrator Deep-Dive Pocket Book (`1200x1500` PNGs) |

---

## Quick Start (Zero Extra Dependencies)

Make sure Claude Code CLI (`claude --version`) and Python 3.11+ are installed. No API keys are stored in code — Claude Code uses your local login or `ANTHROPIC_API_KEY`.

```powershell
cd pr-review-demo
python review_pr.py
```

Optional CI mode (returns exit code `1` whenever the deterministic gate is `BLOCK_PR`):

```powershell
python review_pr.py --fail-on-block
```

### Built-In Claude CLI Trace Inspector GUI

Every `python review_pr.py` run captures full `--output-format stream-json --verbose` traces (exact inputs, raw NDJSON output, stderr, and local/UTC timestamps) into `traces/<YYYY-MM-DD_HH-MM-SS>/` (automatically gitignored so local paths stay on your machine; pass `--no-trace` to disable).

Launch the zero-dependency 3-pane Trace Inspector GUI:

```powershell
python trace_viewer.py
```

Open `http://127.0.0.1:8770` to inspect:
- **Left Pane:** Parallel specialist calls (`security`, `bugs`, `style`) with exact start/end times, tool counts, and cost
- **Center Pane:** Logical turns (grouped by `message.id`) showing `Thinking`, `tool_use` calls, expandable `tool_result` outputs, and the final structured findings
- **Right Pane:** Exact raw JSON / `Full NDJSON` / `Prompt` / `Schema` / `Stderr` with live search and one-click copy

See the 4-page visual guide in [`trace-inspector-book/`](trace-inspector-book/).

---

## Verified Live Run Receipt

| Specialist | Verdict | Findings | Turns | Time (s) | Cost (USD) |
|---|---|---:|---:|---:|---:|
| `security` | `BLOCK_PR` | 2 (`SEC-01`, `SEC-02`) | 4 | `23.50s` | `$0.0251` |
| `bugs` | `BLOCK_PR` | 3 (`BUG-01`, `BUG-02`, `BUG-03`) | 4 | `33.63s` | `$0.0325` |
| `style` | `NEEDS_CHANGES` | 6 (`STYLE-01`, `STYLE-02` ×5) | 4 | `23.56s` | `$0.0269` |
| **Deterministic Merger** | **`BLOCK_PR`** | **11 total (0 duplicates)** | 0 | `0.00s` | **`$0.0000`** |

- **Severity Breakdown:** `1 CRITICAL` · `3 HIGH` · `2 MEDIUM` · `5 LOW`
- **Parallel Wall-Clock Time:** **`33.66s`** vs **`80.69s`** sequential → **`2.40x faster`**
- **Total API Cost:** **`$0.0845`** (~8.5 cents for 3 full repo-reading specialist subagents)

---

## Two Real-World Engineering Lessons Caught Live

1. **Always close `stdin` when calling `claude -p` from `subprocess.run`:**
   Pass `stdin=subprocess.DEVNULL` whenever you are not piping input into `claude -p`. Without it on Windows, `claude -p` waits indefinitely for stdin EOF.
2. **Never trust prompt instructions alone for merge-blocking severity:**
   Before adding our deterministic severity cap, the Style Reviewer returned `verdict: NEEDS_CHANGES` while still tagging style nits as `HIGH`. Adding `MAX_SEVERITY_BY_REVIEWER = {"style": "MEDIUM", ...}` in `review_pr.py` guarantees a style nit can **never** trigger `BLOCK_PR` in CI.

---

## Visual Code Walkthrough Pocket Book (6 Pages)

Read these 6 pages in order as a companion guide to every file in this folder ([`pocket-book/`](pocket-book/)):
1. `page-01-repo-map-and-three-players.png` — Repo map + Manager vs. Tools (CLI) vs. Brain (LLM)
2. `page-02-three-input-files.png` — `user_service.py` (before PR) + `pr.diff` (proposed updates) + `CLAUDE.md`
3. `page-03-ping-pong-loop-and-autoload.png` — How `CLAUDE.md` auto-loads on every run + 4-turn Brain ↔ Hands ping-pong trace
4. `page-04-parallel-specialists-in-code.png` — 3 lane prompts + shared schema + `ThreadPoolExecutor` + `stdin=subprocess.DEVNULL`
5. `page-05-merger-and-severity-ceiling.png` — Run #1 production catch + deterministic `merge_and_gate()` & severity ceiling
6. `page-06-live-receipt-and-next-steps.png` — Live terminal receipt (`2.40x` faster, `$0.0845`) + Levels 1 → 2 → 3 ladder
