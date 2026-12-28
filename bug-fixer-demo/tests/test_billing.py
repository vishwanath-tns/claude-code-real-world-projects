"""Unit tests for the Subscription Billing & Discount Engine."""

from __future__ import annotations

import unittest

from src.billing import calculate_invoice_total, calculate_prorated_credit


class TestInvoiceTotal(unittest.TestCase):
    def test_no_discount_with_tax(self) -> None:
        self.assertEqual(calculate_invoice_total(10000, discount_pct=0.0, tax_rate=0.10), 11000)

    def test_discount_applied_before_tax(self) -> None:
        # $100.00 with 20% discount -> $80.00; 10% tax on $80.00 -> $88.00 (8800 cents)
        self.assertEqual(calculate_invoice_total(10000, discount_pct=20.0, tax_rate=0.10), 8800)

    def test_full_discount_zeroes_tax(self) -> None:
        # 100% discount should result in $0.00 even when tax_rate > 0
        self.assertEqual(calculate_invoice_total(5000, discount_pct=100.0, tax_rate=0.18), 0)

    def test_invalid_discount_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            calculate_invoice_total(10000, discount_pct=-5.0, tax_rate=0.10)
        with self.assertRaises(ValueError):
            calculate_invoice_total(10000, discount_pct=120.0, tax_rate=0.10)

    def test_negative_subtotal_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            calculate_invoice_total(-100, discount_pct=10.0, tax_rate=0.10)


class TestProratedCredit(unittest.TestCase):
    def test_half_month_used(self) -> None:
        self.assertEqual(calculate_prorated_credit(3000, days_used=15, billing_cycle_days=30), 1500)

    def test_days_used_exceeds_cycle_returns_zero(self) -> None:
        # Never return a negative credit when days_used > billing_cycle_days
        self.assertEqual(calculate_prorated_credit(3000, days_used=35, billing_cycle_days=30), 0)

    def test_zero_or_negative_cycle_days_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            calculate_prorated_credit(3000, days_used=5, billing_cycle_days=0)
        with self.assertRaises(ValueError):
            calculate_prorated_credit(3000, days_used=5, billing_cycle_days=-10)


if __name__ == "__main__":
    unittest.main()
