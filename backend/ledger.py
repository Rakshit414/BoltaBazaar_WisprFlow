"""Integer-paise ledger arithmetic and append-only balance rules."""

from __future__ import annotations

from typing import Any, Iterable, Mapping

CREDIT_GIVEN = "CREDIT_GIVEN"
PAYMENT_RECEIVED = "PAYMENT_RECEIVED"
CASH_SALE = "CASH_SALE"


def calculate_balance_paise(transactions: Iterable[Mapping[str, Any]]) -> int:
    """Calculate customer outstanding udhaar in integer paise from active transactions.

    Rules:
    - Voided transactions (voided_at is not None) are excluded.
    - Balance = Total CREDIT_GIVEN - Total PAYMENT_RECEIVED.
    - CASH_SALE does not affect customer udhaar.
    """
    balance = 0
    for tx in transactions:
        if tx.get("voided_at") is not None:
            continue
        amount_paise = int(tx["amount_paise"])
        if amount_paise <= 0:
            raise ValueError("Transaction amount_paise must be positive")
        tx_type = tx["type"]
        if tx_type == CREDIT_GIVEN:
            balance += amount_paise
        elif tx_type == PAYMENT_RECEIVED:
            balance -= amount_paise
        elif tx_type == CASH_SALE:
            continue
        else:
            raise ValueError(f"Unsupported transaction type: {tx_type!r}")
    return balance


def preview_balance_after_paise(
    current_balance_paise: int,
    tx_type: str,
    amount_paise: int,
) -> int:
    """Compute projected integer-paise balance for confirmation preview."""
    if amount_paise <= 0:
        raise ValueError("amount_paise must be positive")
    if tx_type == CREDIT_GIVEN:
        return current_balance_paise + amount_paise
    if tx_type == PAYMENT_RECEIVED:
        return current_balance_paise - amount_paise
    if tx_type == CASH_SALE:
        return current_balance_paise
    raise ValueError(f"Unsupported transaction type: {tx_type!r}")
