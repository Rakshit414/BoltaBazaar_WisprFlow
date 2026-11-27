import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from customers import match_customer_candidates
from ledger import calculate_balance_paise, preview_balance_after_paise


def test_integer_paise_balance_calculation_excludes_voided_and_cash_sale():
    txs = [
        {"type": "CREDIT_GIVEN", "amount_paise": 50000, "voided_at": None},
        {"type": "PAYMENT_RECEIVED", "amount_paise": 20000, "voided_at": None},
        {"type": "CASH_SALE", "amount_paise": 30000, "voided_at": None},
        {"type": "CREDIT_GIVEN", "amount_paise": 99900, "voided_at": "2026-11-27T10:00:00Z"},
    ]
    assert calculate_balance_paise(txs) == 30000


def test_preview_balance_after_paise():
    assert preview_balance_after_paise(30000, "CREDIT_GIVEN", 15000) == 45000
    assert preview_balance_after_paise(30000, "PAYMENT_RECEIVED", 10000) == 20000
    assert preview_balance_after_paise(30000, "CASH_SALE", 25000) == 30000


def test_customer_candidate_matching_detects_duplicate_surnames():
    customers = [
        {"id": "1", "name": "Ramesh Sharma", "normalized_name": "ramesh sharma", "aliases": []},
        {"id": "2", "name": "Suresh Sharma", "normalized_name": "suresh sharma", "aliases": []},
        {"id": "3", "name": "Gupta", "normalized_name": "gupta", "aliases": []},
    ]
    matches = match_customer_candidates("Sharma ji", customers)
    assert [m["name"] for m in matches] == ["Ramesh Sharma", "Suresh Sharma"]
