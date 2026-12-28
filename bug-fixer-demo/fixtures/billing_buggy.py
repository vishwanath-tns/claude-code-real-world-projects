"""Subscription Billing & Discount Engine (integer cents)."""

from __future__ import annotations


def calculate_invoice_total(
    subtotal_cents: int,
    discount_pct: float = 0.0,
    tax_rate: float = 0.0,
) -> int:
    """Calculate final invoice total in integer cents.

    Rules:
    - subtotal_cents must be >= 0
    - discount_pct must be between 0.0 and 100.0 (inclusive)
    - tax_rate must be between 0.0 and 1.0 (inclusive)
    - Apply percentage discount to subtotal_cents FIRST, then apply tax_rate
      to the discounted subtotal, and round to the nearest integer cent.
    """
    if subtotal_cents < 0:
        raise ValueError("subtotal_cents must be >= 0")
    if tax_rate < 0.0 or tax_rate > 1.0:
        raise ValueError("tax_rate must be between 0.0 and 1.0")

    # BUG 1a: Missing validation for discount_pct (< 0 or > 100).
    # BUG 1b: Applies tax BEFORE discount instead of applying discount first.
    taxed = subtotal_cents * (1.0 + tax_rate)
    discount_amount = subtotal_cents * (discount_pct / 100.0)
    return round(taxed - discount_amount)


def calculate_prorated_credit(
    monthly_cents: int,
    days_used: int,
    billing_cycle_days: int = 30,
) -> int:
    """Calculate prorated refund credit in integer cents for unused days.

    Rules:
    - monthly_cents must be >= 0
    - days_used must be >= 0
    - billing_cycle_days must be > 0 (raise ValueError otherwise)
    - If days_used >= billing_cycle_days, credit is 0 (never negative)
    - Otherwise, credit = round(monthly_cents * (billing_cycle_days - days_used) / billing_cycle_days)
    """
    if monthly_cents < 0:
        raise ValueError("monthly_cents must be >= 0")
    if days_used < 0:
        raise ValueError("days_used must be >= 0")

    # BUG 2a: Missing validation for billing_cycle_days <= 0 (ZeroDivisionError).
    # BUG 2b: Missing clamp when days_used > billing_cycle_days (returns negative credit).
    unused_days = billing_cycle_days - days_used
    return round(monthly_cents * unused_days / billing_cycle_days)
