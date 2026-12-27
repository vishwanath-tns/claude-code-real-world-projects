# Project 1: Meeting Notes → Clean JSON (Level 1 — One Request)

> **Goal:** Turn messy, human meeting notes into strict, parser-ready JSON using **one single headless Claude Code CLI call**, **zero tools**, and **zero agent loop** — for ~2.2 cents.

---

## Architecture (Level 1: One Request)

```text
notes.txt (raw human transcript)
        │
        ▼
  claude -p  (--model haiku, --tools="", --json-schema form.json)
        │
        ▼
result.json (strict structured_output: actions[] + open_questions[])
```

### Why Level 1 (Not an Agent)?
- The input is already in one text file (`notes.txt`).
- No external lookups, file edits, or multi-step reasoning are required.
- Turning off all tools (`--tools=""`) prevents Claude from wasting turns or token budget in an unnecessary agent loop.
- Enforcing `--json-schema` guarantees downstream code (Slack, Jira, Linear, or a database) receives exact fields every time instead of conversational text like *"Sure! Here are your action items..."*.

---

## Project Files

| File | Purpose |
|---|---|
| [`notes.txt`](notes.txt) | A 6-line realistic team sync transcript containing tasks, owners, dates, and 1 hidden open question. |
| [`form.json`](form.json) | A strict JSON Schema contract requiring `actions[]` (`owner`, `task`, `due_date`) and `open_questions[]`. |
| [`extract_notes.py`](extract_notes.py) | Cross-platform Python version (standard library only, zero `pip install`, zero API keys in code). |

### Why Keep Transcripts in `notes.txt`?
Never hardcode raw text inside your CLI command. Piping `notes.txt` into `stdin` lets you run the exact same command across 100 future meetings without editing the prompt.

---

## Step-by-Step Walkthrough

### Step 1: Enter the Project Folder
```powershell
cd meeting-notes-demo
```

### Step 2: Prepare `$schema` (Windows PowerShell 5.1 Quote Fix)
Windows PowerShell 5.1 strips raw double quotes (`"`) when passing JSON strings to native CLI executables. Collapse `form.json` to one line and escape quotes first:

```powershell
$schema = (Get-Content .\form.json -Raw) -replace '\s+',' ' -replace '"','\"'
```

- `Get-Content .\form.json -Raw` reads the entire file as a single string (instead of an array of lines).
- `-replace '\s+',' '` flattens newlines and extra whitespace into single spaces.
- `-replace '"','\"'` escapes every double quote so the CLI receives valid JSON.

### Step 3: Run Headless Claude CLI Live
```powershell
Get-Content .\notes.txt -Raw | claude `
  -p "Extract action items and open questions from these notes." `
  --model haiku `
  --tools="" `
  --output-format json `
  --json-schema $schema > result.json
```

#### What Every Flag Does
| Flag | Meaning |
|---|---|
| `-p "..."` | Runs Claude in non-interactive **print (headless)** mode for scripts and pipelines. |
| `--model haiku` | Uses the fastest, lowest-cost Claude model — ideal for structured extraction. |
| `--tools=""` | Disables all file/shell tools so Claude executes a single clean request with zero tool calls. |
| `--output-format json` | Returns a JSON wrapper with `structured_output`, token usage, latency, and `total_cost_usd`. |
| `--json-schema $schema` | Enforces `form.json` so every required key is guaranteed present. |

*(On macOS/Linux Bash, you can skip the quote-escaping workaround and pass `--json-schema "$(cat form.json)"` directly.)*

### Option B: Run the Cross-Platform Python Version (Windows / macOS / Linux)
Zero external packages required (uses Python's standard library + your local `claude` CLI auth — **no API keys stored in code**):

```bash
cd meeting-notes-demo
python extract_notes.py
```

---

## Step 4: Inspect the Output (`result.json`)

```powershell
$res = Get-Content .\result.json -Raw | ConvertFrom-Json
$res.structured_output | ConvertTo-Json -Depth 5
Write-Host ("Total Cost: `${0:N4}" -f $res.total_cost_usd)
```

### Verified Live Output
From the 6 lines in `notes.txt`, Claude Haiku cleanly extracted:
1. **Rohan** — Fix the login timeout bug *(Due: Thu evening)*
2. **Ananya** — Update the pricing FAQ page *(Due: Fri before noon)*
3. **Rohan** — Send the final test report to Priya *(Due: Fri morning)*
4. **Priya** — Check with ops whether support got the new refund policy doc *(Due: TBD — inferred!)*
5. **`open_questions[0]`** — *"Did the support team receive the new refund policy doc?"*

### Live Cost Receipt
| Metric | Verified Value |
|---|---|
| Status | `success` |
| Model | `haiku-4.5` |
| Tools Used | `0` |
| Total Run Cost | **`$0.022` (~2.2 cents)** |

At ~2.2 cents per run, `$5.00` in prepaid credits covers **220+ meeting transcripts**.

---

## 4-Page Handwritten Pocket Book

| Page 1 — Setup & Transcript | Page 2 — JSON Contract (`form.json`) |
|---|---|
| ![Page 1](pocket-book/page-01-setup-and-files.png) | ![Page 2](pocket-book/page-02-json-contract-form.png) |

| Page 3 — Run Live & Windows Fix | Page 4 — Live Output & Cost Receipt |
|---|---|
| ![Page 3](pocket-book/page-03-run-command-and-fix.png) | ![Page 4](pocket-book/page-04-live-result-and-receipt.png) |

---

## Why `CLAUDE.md` Is Skipped Here
This project passes a single self-contained file with `--tools=""`. There is no codebase to navigate or edit, so `CLAUDE.md` is intentionally skipped here and introduced in **Project 3**.

---

**Next Project →** [Project 2: Support Ticket Triage & Refund Check](../support-triage-demo/README.md)
