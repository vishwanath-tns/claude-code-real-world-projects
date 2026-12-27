# Claude Code Real-World Projects (5-Part Hands-On Series)

A progressive, hands-on engineering series showing how to match the right level of AI autonomy to real-world problems using the **Claude Code CLI** — from a single structured request all the way to parallel subagents and safety-caged workflows.

## Series Roadmap

| # | Project | Architecture Level | Folder | Status |
|---|---|---|---|---|
| 1 | **Meeting Notes → Clean JSON** | Level 1: One Request (`--json-schema`, `--tools=""`) | [`meeting-notes-demo/`](meeting-notes-demo/) | Live & Verified |
| 2 | **Support Ticket Triage & Refund Check** | Level 2: Routing Workflow (AI Classify → Zero-AI Code Gate → AI Draft) | [`support-triage-demo/`](support-triage-demo/) | Live & Verified |
| 3 | **Automated PR Code Review** | Level 3: Parallel Read-Only Subagents + `CLAUDE.md` | *Coming next* | Planned |
| 4 | **Automated Bug Fixer (Draft PR)** | Level 4: Sandboxed Agent Loop + `PreToolUse` Hooks | *Coming next* | Planned |
| 5 | **Hybrid Incident Triage Pipeline** | Level 5: Workflow + Subagents + Human Approval Gate | *Coming next* | Planned |

## Prerequisites
- [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code) installed (`claude --version`)
- Prepaid Anthropic API credits configured (each demo run costs ~$0.01–$0.02 using Claude Haiku)
- Windows PowerShell 5.1+ (or equivalent Bash/zsh shell)
