# Project 2: Support Ticket Triage & Refund Check (Level 2 — Routing Workflow)

A 3-step routing workflow that proves a core production rule: **use AI where human language is messy, and use deterministic code where money rules must be 100% exact.**

```text
ticket.txt  -->  [1. AI Classifier (Haiku)]  -->  [2. Pure-Code Policy Gate ($0)]  -->  [3. AI Reply Drafter (Haiku)]
```

## Files
- `orders.json` — Source-of-truth order database (Claude never modifies this)
- `classify-schema.json` — Strict 4-field classifier schema (`intent`, `urgency`, `order_id`, `summary`) — intentionally contains **no** `approve_refund` field
- `ticket-1-valid.txt` — Valid 12-day order (`ORD-101`, $49) → `AUTO_REFUND_APPROVED`
- `ticket-2-expired.txt` — Urgent 45-day order (`ORD-102`, $75, `"URGENT!!"`) → `REFUND_DENIED_PAST_30_DAYS`
- `triage.ps1` — End-to-end Windows PowerShell 5.1 orchestration script

## Run Both Live Tests (Windows PowerShell 5.1)
```powershell
.\triage.ps1 -TicketFile .\ticket-1-valid.txt
.\triage.ps1 -TicketFile .\ticket-2-expired.txt
```

## Live Benchmark
| Test Ticket | Order Details | Step 2 Code Gate Decision | Live Total Cost |
|---|---|---|---|
| `ticket-1-valid.txt` (Meera) | `ORD-101`, $49, 12 days | `AUTO_REFUND_APPROVED` | $0.0099 (~1.0¢) |
| `ticket-2-expired.txt` (Karthik) | `ORD-102`, $75, 45 days, `"URGENT!!"` | `REFUND_DENIED_PAST_30_DAYS` | $0.0170 (~1.7¢) |

- **Step 2 Policy Gate Cost:** $0.0000 (0% hallucination risk, never caves to urgent wording)
- **Tools Enabled:** `0` (`--tools=""`)
