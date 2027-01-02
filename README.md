# Claude Code Real-World Projects (5-Part Hands-On Series)

> **Build real production AI systems with the right level of autonomy — never over-engineer an agent when a single structured request or a deterministic code gate does the job faster, safer, and for ~1–2 cents.**

This repository contains the complete, runnable, beginner-friendly code for a **5-part hands-on series** using the **Claude Code CLI** (`claude -p`). Each project steps up one level of autonomy — starting from a single zero-tool JSON extraction call and progressing to deterministic routing workflows, parallel read-only subagents with `CLAUDE.md`, safety-caged bug fixers, and hybrid incident pipelines.

---

## Why This Series Exists

Most teams jump straight to autonomous multi-agent loops for problems that don't need them. That leads to slow runs, unpredictable outputs, hallucinated business logic, and runaway token bills.

This series teaches the **autonomy ladder** by building 5 concrete, real-world projects from scratch and measuring real latency and real dollar cost on every run:

| # | Project | Architecture Level | Key Claude Code Features | Folder | Status |
|---|---|---|---|---|---|
| 1 | **Meeting Notes → Clean JSON** | **Level 1:** One Request | Headless `-p`, `--model haiku`, `--tools=""`, `--json-schema` | [`meeting-notes-demo/`](meeting-notes-demo/) | Live & Verified |
| 2 | **Support Ticket Triage & Refund Check** | **Level 2:** Routing Workflow | 2× Haiku calls + Zero-AI deterministic policy gate (`$0.0000`) | [`support-triage-demo/`](support-triage-demo/) | Live & Verified |
| 3 | **Automated PR Code Review** | **Level 3:** Parallel Subagents | Read-only specialist subagents + `CLAUDE.md` repo standards | [`pr-review-demo/`](pr-review-demo/) | Live & Verified |
| 4 | **Automated Bug Fixer (Draft PR)** | **Level 4:** Sandboxed Agent | Bounded agent loop + `PreToolUse` safety hooks + `CLAUDE.md` | [`bug-fixer-demo/`](bug-fixer-demo/) | Live & Verified |
| 5 | **Hybrid Incident Triage Pipeline** | **Level 5:** Hybrid Pipeline | Deterministic workflow + specialist subagents + human approval | *Coming next* | Planned |

---

## Where `CLAUDE.md` Fits (And Why Projects 1–2 Skip It)

- **Projects 1 & 2 (No `CLAUDE.md` needed):** Claude runs in headless `--tools=""` mode with small, explicit inputs (a 6-line transcript or a single customer email). There is no repository codebase to explore or edit, so adding `CLAUDE.md` would add unnecessary context noise.
- **Projects 3 & 4 (`CLAUDE.md` becomes essential):** Claude reads and reviews/edits real repository code. `CLAUDE.md` teaches Claude your coding conventions, security rules, test commands, and architectural boundaries automatically on every run.

---

## Prerequisites

1. **Claude Code CLI** installed and authenticated (`claude --version`)
2. **Anthropic API prepaid credits** (even `$5.00` buys **200–350+ live runs** across Projects 1 and 2 using Claude Haiku)
3. **Windows PowerShell 5.1+** (each project README also notes how to adapt for Bash/macOS/Linux)

---

## Quick Start

```powershell
git clone https://github.com/vishwanath-tns/claude-code-real-world-projects.git
cd claude-code-real-world-projects
```

Then open any completed project folder and follow its detailed step-by-step README:
- [Project 1 — Meeting Notes → Clean JSON](meeting-notes-demo/README.md)
- [Project 2 — Support Ticket Triage & Refund Check](support-triage-demo/README.md)
- [Project 3 — Automated PR Code Review](pr-review-demo/README.md)
- [Project 4 — Automated Bug Fixer (Draft PR)](bug-fixer-demo/README.md)

---

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for version history and security hardening releases (including [Project 4's changelog](bug-fixer-demo/CHANGELOG.md)).
