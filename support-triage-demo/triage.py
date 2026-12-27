"""Project 2: Support Ticket Triage & Refund Check (Level 2 — Routing Workflow)

Cross-platform Python version (Windows, macOS, Linux) using only the Python
standard library + Claude Code CLI. Zero API keys are stored in code: the
Claude Code CLI automatically uses your local login or ANTHROPIC_API_KEY env var.

Pipeline:
    ticket.txt -> [1. AI Classifier (Haiku)]
               -> [2. Deterministic Policy Gate (Pure Python, $0.0000)]
               -> [3. AI Reply Drafter (Haiku, obeys locked decision)]

Usage:
    python triage.py ticket-1-valid.txt
    python triage.py ticket-2-expired.txt
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def resolve_claude_bin() -> str:
    """Locate the Claude Code CLI executable across Windows, macOS, and Linux."""
    claude_bin = shutil.which("claude") or shutil.which("claude.cmd")
    if not claude_bin:
        raise FileNotFoundError(
            "Could not find 'claude' on PATH. Install Claude Code CLI first."
        )
    return claude_bin


def call_claude(prompt: str, stdin_text: str, json_schema: str | None = None) -> dict[str, Any]:
    """Run a single headless Claude Haiku call with all tools disabled."""
    cmd = [
        resolve_claude_bin(),
        "-p",
        prompt,
        "--model",
        "haiku",
        "--tools=",
        "--output-format",
        "json",
    ]
    if json_schema is not None:
        cmd.extend(["--json-schema", json_schema])

    proc = subprocess.run(
        cmd,
        input=stdin_text,
        text=True,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Claude CLI failed ({proc.returncode}): {proc.stderr or proc.stdout}")
    return json.loads(proc.stdout)


def evaluate_policy_gate(triage: dict[str, Any], orders: list[dict[str, Any]]) -> tuple[str, str]:
    """Step 2: Pure-Python deterministic policy gate ($0.0000 AI cost, 0% hallucination)."""
    intent = str(triage.get("intent", "")).strip()
    order_id = str(triage.get("order_id", "")).strip()
    order = next((row for row in orders if row.get("order_id") == order_id), None)

    if intent != "refund":
        return (
            f"ROUTE_TO_{intent.upper()}",
            f"Non-refund ticket routed to the {intent} team.",
        )
    if order is None:
        return (
            "HUMAN_ESCALATE_ORDER_NOT_FOUND",
            f"Order ID '{order_id}' was not found in orders.json.",
        )
    if order.get("fraud_flag") is True:
        return (
            "HUMAN_ESCALATE_FRAUD",
            "Account has an active fraud flag; manual review required.",
        )
    if int(order["order_age_days"]) > 30:
        return (
            "REFUND_DENIED_PAST_30_DAYS",
            f"Order {order['order_id']} is {order['order_age_days']} days old (policy limit is 30 days).",
        )
    if float(order["amount_usd"]) > 100:
        return (
            "HUMAN_ESCALATE_HIGH_VALUE",
            f"Order {order['order_id']} is ${order['amount_usd']} (over $100 auto-refund limit).",
        )

    return (
        "AUTO_REFUND_APPROVED",
        f"Order {order['order_id']} (${order['amount_usd']}, {order['order_age_days']} days old) meets all refund rules.",
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Project 2: Support Ticket Triage & Refund Check (Level 2 Routing Workflow)"
    )
    parser.add_argument("ticket_file", help="Path to the raw customer ticket .txt file")
    args = parser.parse_args()

    project_dir = Path(__file__).resolve().parent
    ticket_path = Path(args.ticket_file)
    ticket_text = ticket_path.read_text(encoding="utf-8")
    schema_compact = json.dumps(
        json.loads((project_dir / "classify-schema.json").read_text(encoding="utf-8"))
    )
    orders = json.loads((project_dir / "orders.json").read_text(encoding="utf-8"))

    print("==================================================")
    print(" PROJECT 2: SUPPORT TICKET TRIAGE & REFUND CHECK")
    print(f" Ticket: {ticket_path.name}")
    print("==================================================")

    # STEP 1: AI Classifier (Claude Haiku, zero tools)
    print("\n[STEP 1] Calling Claude Haiku (AI Classifier)...")
    step1 = call_claude("Classify this support ticket.", ticket_text, json_schema=schema_compact)
    triage = step1["structured_output"]
    print(f"  Intent   : {triage['intent']}")
    print(f"  Urgency  : {triage['urgency']}")
    print(f"  Order ID : {triage['order_id']}")
    print(f"  Summary  : {triage['summary']}")
    print(f"  Step 1 Cost: ${float(step1.get('total_cost_usd', 0.0)):.4f}")

    # STEP 2: Deterministic Policy Gate (Pure Python, ZERO AI!)
    print("\n[STEP 2] Running Deterministic Policy Gate (ZERO AI)...")
    decision, reason = evaluate_policy_gate(triage, orders)
    print(f"  LOCKED DECISION : {decision}")
    print(f"  EXACT REASON    : {reason}")

    # STEP 3: Focused Reply Drafter (Claude Haiku, zero tools)
    print("\n[STEP 3] Calling Claude Haiku (Focused Reply Drafter)...")
    draft_input = (
        f"CUSTOMER EMAIL:\n{ticket_text}\n\n"
        f"LOCKED POLICY DECISION (DO NOT CONTRADICT THIS):\n"
        f"Decision: {decision}\n"
        f"Reason: {reason}\n"
    )
    draft_prompt = (
        "Draft a polite, clear, 3-to-4 sentence customer support reply that strictly obeys "
        "the LOCKED POLICY DECISION. Never promise a refund if the decision is denied or "
        "escalated. Sign off as Acme Support."
    )
    step3 = call_claude(draft_prompt, draft_input)

    print("\n--- FINAL CUSTOMER REPLY ---")
    print(step3.get("result", "").strip())
    print("----------------------------")

    total_cost = float(step1.get("total_cost_usd", 0.0)) + float(step3.get("total_cost_usd", 0.0))
    print(f"\nTotal Workflow Cost (Step 1 + Step 3): ${total_cost:.4f} | Step 2 Code Cost: $0.0000")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
