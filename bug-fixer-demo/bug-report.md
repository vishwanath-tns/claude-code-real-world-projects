# Bug Report: Billing Calculation & Proration Failures

## Summary
Customers reported two billing calculation bugs in `src/billing.py`:

1. **Discounted invoices are overcharged tax (and invalid discount percentages aren't rejected):**
   - A $100.00 invoice with a 20% discount and 10% tax is charging $90.00 instead of $88.00 because tax is being computed before the discount is applied.
   - A 100% discount still charges tax instead of $0.00.
   - Discount percentages outside `0..100` do not raise `ValueError`.

2. **Prorated credit crashes on `billing_cycle_days <= 0` and returns negative credits when `days_used > billing_cycle_days`:**
   - Passing `billing_cycle_days=0` raises `ZeroDivisionError` instead of `ValueError`.
   - Passing `days_used=35` on a 30-day cycle returns `-500` instead of `0`.

## Acceptance Criteria
- Fix both bugs in `src/billing.py` following `CLAUDE.md`.
- Do NOT modify `tests/test_billing.py`.
- All unit tests in `python -m unittest discover -s tests -v` must pass.
