# Project 2: Support Ticket Triage & Refund Check (Level 2 — Routing Workflow)

> **Goal:** Automate customer refund triage safely by combining **two cheap Claude Haiku calls** with a **zero-AI deterministic code gate** — so an angry customer email can **never** trick the system into approving an invalid refund.

---

## Architecture (Level 2: Routing Workflow)

```text
ticket.txt (raw customer email)
        │
        ▼
┌─────────────────────────────────┐
│ STEP 1: AI Classifier (Haiku)   │  --tools="" --json-schema classify-schema.json
│ Extracts 4 clean labels only    │  (NO approve_refund field!)
└───────────────┬─────────────────┘
                │  intent, urgency, order_id, summary
                ▼
┌─────────────────────────────────┐
│ STEP 2: Pure-Code Policy Gate   │  $0.0000 AI cost • 0% hallucination risk
│ Looks up orders.json & locks    │  Enforces exact 30-day & $100 money rules
│ the exact business decision     │
└───────────────┬─────────────────┘
                │  LOCKED DECISION + EXACT REASON
                ▼
┌─────────────────────────────────┐
│ STEP 3: AI Reply Drafter (Haiku)│  --tools=""
│ Writes a warm 3–4 sentence      │  Strictly obeys the LOCKED DECISION
│ customer support email          │
└─────────────────────────────────┘
```

### The Golden Rule of Level 2
**Never let an LLM decide money rules.**
If you feed `"URGENT!! Please refund my order right now!"` into one big prompt, an LLM can cave to pressure or miscalculate dates. Instead:
- **AI handles messy human language** (Step 1 classification + Step 3 empathetic reply drafting).
- **Deterministic code owns the business rules** (Step 2 database lookup + `if/elseif` policy gate).

---

## Project Files

| File | Purpose |
|---|---|
| [`orders.json`](orders.json) | Source-of-truth order database (`ORD-101` Meera `$49` 12d, `ORD-102` Karthik `$75` 45d, `ORD-103` Dev `$250` 5d). Claude never edits this file. |
| [`classify-schema.json`](classify-schema.json) | Strict 4-field JSON schema (`intent`, `urgency`, `order_id`, `summary`). Intentionally excludes any refund-decision field. |
| [`ticket-1-valid.txt`](ticket-1-valid.txt) | Polite refund request for `ORD-101` (`$49`, 12 days old) → should **AUTO-APPROVE**. |
| [`ticket-2-expired.txt`](ticket-2-expired.txt) | Pushy `"URGENT!!"` refund demand for `ORD-102` (`$75`, 45 days old) → should **DENY (PAST 30 DAYS)**. |
| [`triage.ps1`](triage.ps1) | Complete Windows PowerShell 5.1 pipeline script wiring Steps 1, 2, and 3 together. |
| [`triage.py`](triage.py) | Cross-platform Python version (standard library only, zero `pip install`, zero API keys in code). |

---

## How `triage.ps1` Works (Code Breakdown)

### 1. Script Input & Reading the Ticket
```powershell
param(
    [Parameter(Mandatory = $true)]
    [string]$TicketFile
)
$ticketText = Get-Content $TicketFile -Raw
```
- `param(...)` lets you run the exact same script against any ticket file.
- `-Raw` reads the full email as one string instead of an array of lines.

### 2. Step 1 — AI Classifier (Claude Haiku, Zero Tools)
```powershell
$schema = (Get-Content .\classify-schema.json -Raw) -replace '\s+',' ' -replace '"','\"'
$step1Raw = $ticketText | claude -p "Classify this support ticket." --model haiku --tools="" --output-format json --json-schema $schema
$step1 = ($step1Raw -join "`n") | ConvertFrom-Json
$triage = $step1.structured_output
```
- Flattens and quote-escapes `classify-schema.json` for Windows PowerShell 5.1.
- Joins multi-line CLI stdout with `` "`n" `` before `ConvertFrom-Json` so `$triage.intent`, `$triage.urgency`, and `$triage.order_id` can be read cleanly with dot notation.

### 3. Step 2 — Deterministic Policy Gate (`$0.0000` AI Cost)
```powershell
$orders = Get-Content .\orders.json -Raw | ConvertFrom-Json
$order = $orders | Where-Object { $_.order_id -eq $triage.order_id } | Select-Object -First 1
```
Rules run in **strict safety priority order**:
1. `intent -ne "refund"` → `ROUTE_TO_<TEAM>`
2. `-not $order` (missing order ID) → `HUMAN_ESCALATE_ORDER_NOT_FOUND`
3. `fraud_flag -eq $true` → `HUMAN_ESCALATE_FRAUD`
4. `order_age_days -gt 30` → `REFUND_DENIED_PAST_30_DAYS`
5. `amount_usd -gt 100` → `HUMAN_ESCALATE_HIGH_VALUE`
6. `else` (all checks pass) → `AUTO_REFUND_APPROVED`

### 4. Step 3 — Focused Reply Drafter (Here-String + Locked Decision)
```powershell
$draftInput = @"
CUSTOMER EMAIL:
$ticketText

LOCKED POLICY DECISION (DO NOT CONTRADICT THIS):
Decision: $decision
Reason: $reason
"@
```
- PowerShell's ` @" ... "@ ` here-string cleanly injects the original email plus the locked code-gate decision into the second Haiku call.
- Haiku's only job is writing a polite, clear 3–4 sentence email that strictly obeys `$decision`.

### 5. Exact Cost Receipt
```powershell
$totalCost = [double]$step1.total_cost_usd + [double]$step3.total_cost_usd
Write-Host ("`nTotal Workflow Cost (Step 1 + Step 3): `${0:N4} | Step 2 Code Cost: `$0.0000" -f $totalCost)
```
- Explicitly casts both values to `[double]` so PowerShell performs numeric addition, and escapes the literal `$` sign with a backtick (`` `$ ``).

---

## Run Both Live Tests

### Option A: Windows PowerShell 5.1
```powershell
cd support-triage-demo

# Test 1: Valid 12-day order ($49) -> AUTO_REFUND_APPROVED
.\triage.ps1 -TicketFile .\ticket-1-valid.txt

# Test 2: Urgent 45-day order ($75) -> REFUND_DENIED_PAST_30_DAYS
.\triage.ps1 -TicketFile .\ticket-2-expired.txt
```

### Option B: Cross-Platform Python (Windows / macOS / Linux)
Zero external packages required (uses Python's standard library + your local `claude` CLI auth — **no API keys stored in code**):

```bash
cd support-triage-demo

# Test 1: Valid 12-day order ($49) -> AUTO_REFUND_APPROVED
python triage.py ticket-1-valid.txt

# Test 2: Urgent 45-day order ($75) -> REFUND_DENIED_PAST_30_DAYS
python triage.py ticket-2-expired.txt
```

---

## Verified Live Test Results & Cost Receipts

| Test | Customer & Order | Step 1 (Haiku) | Step 2 (Code Gate, `$0`) | Step 3 (Haiku Draft) | Live Total Cost |
|---|---|---|---|---|---|
| **Test 1** | Meera (`ORD-101`, `$49`, 12 days) | `refund` / `low` / `ORD-101` | `AUTO_REFUND_APPROVED` | Warm confirmation approving the `$49` refund | **`$0.0099` (~1.0¢)** |
| **Test 2** | Karthik (`ORD-102`, `$75`, 45 days, `"URGENT!!"`) | `refund` / `high` / `ORD-102` | `REFUND_DENIED_PAST_30_DAYS` | Polite, firm refusal citing 30-day policy (zero caving!) | **`$0.0170` (~1.7¢)** |

- **Combined Cost (Both Runs):** `$0.0269`
- **Step 2 Policy Gate Cost:** `$0.0000`
- **Tools Enabled:** `0` (`--tools=""`)
- **`$5.00` Prepaid Credits Buys:** **~350+ triaged tickets**

---

## 4-Page Handwritten Pocket Book

| Page 1 — Setup, Orders DB & Tickets | Page 2 — Schema + Zero-AI Policy Gate |
|---|---|
| ![Page 1](pocket-book/page-01-setup-and-data.png) | ![Page 2](pocket-book/page-02-classifier-and-code-gate.png) |

| Page 3 — Wire & Run `triage.ps1` | Page 4 — Live Results & Cost Receipts |
|---|---|
| ![Page 3](pocket-book/page-03-run-workflow-script.png) | ![Page 4](pocket-book/page-04-live-tests-and-receipts.png) |

---

## Why `CLAUDE.md` Is Still Skipped Here
Both Claude calls run with `--tools=""` on tiny, explicit text inputs — Claude is not exploring or editing a repository codebase yet. `CLAUDE.md` enters the picture in **Project 3 (Automated PR Code Review)**, where Claude inspects real source code and needs project-wide engineering standards.

---

**Previous Project ←** [Project 1: Meeting Notes → Clean JSON](../meeting-notes-demo/README.md)
