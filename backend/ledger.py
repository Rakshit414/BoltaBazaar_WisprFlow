"""Integer-paise ledger arithmetic and atomic append-only PostgreSQL operations."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any, Iterable, Mapping, Optional
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from customers import (
    create_customer_record,
    get_customer_by_id,
    list_customers_with_balances,
    resolve_customer_match,
)
from schemas import (
    AppLanguage,
    ConfirmTransactionRequest,
    ConfirmTransactionResponse,
    CustomerHistoryItem,
    CustomerHistoryResponse,
    CustomerSummary,
    DailySummaryResponse,
    TargetTransactionPreview,
)
from utils import (
    extract_correction_amounts,
    format_inr_from_paise,
    normalize_amount_paise,
    normalize_customer_name,
    rupees_to_paise,
)

CREDIT_GIVEN = "CREDIT_GIVEN"
PAYMENT_RECEIVED = "PAYMENT_RECEIVED"
CASH_SALE = "CASH_SALE"
IST = ZoneInfo("Asia/Kolkata")


class AmbiguousCustomerError(Exception):
    def __init__(self, candidates: list[dict[str, Any]]):
        super().__init__("Ambiguous customer match")
        self.candidates = candidates


class AmbiguousTargetTransactionError(Exception):
    def __init__(self, candidates: list[TargetTransactionPreview]):
        super().__init__("Ambiguous target transaction")
        self.candidates = candidates


class LedgerBusinessError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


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


def get_ist_day_bounds(target_date: Optional[date] = None) -> tuple[date, datetime, datetime]:
    """Return (ist_date, start_dt_ist, end_dt_ist) for Asia/Kolkata day boundaries."""
    resolved_date = target_date or datetime.now(IST).date()
    start_dt = datetime.combine(resolved_date, time.min, tzinfo=IST)
    end_dt = start_dt + timedelta(days=1)
    return resolved_date, start_dt, end_dt


def calculate_daily_summary_from_rows(
    day_transactions: Iterable[Mapping[str, Any]],
    customers_with_balances: Iterable[Mapping[str, Any]],
    target_date: date,
    lang: AppLanguage = "hi",
) -> DailySummaryResponse:
    """Compute daily summary metrics in integer paise from active ledger rows."""
    credit_paise = 0
    payment_paise = 0
    cash_paise = 0
    tx_count = 0

    for tx in day_transactions:
        if tx.get("voided_at") is not None:
            continue
        amt = int(tx["amount_paise"])
        if amt <= 0:
            raise ValueError("Transaction amount_paise must be positive")
        tx_type = tx["type"]
        if tx_type == CREDIT_GIVEN:
            credit_paise += amt
        elif tx_type == PAYMENT_RECEIVED:
            payment_paise += amt
        elif tx_type == CASH_SALE:
            cash_paise += amt
        else:
            raise ValueError(f"Unsupported transaction type: {tx_type!r}")
        tx_count += 1

    active_customers = 0
    total_outstanding_paise = 0
    for cust in customers_with_balances:
        if int(cust.get("transaction_count", 0)) > 0:
            active_customers += 1
        bal = int(cust.get("balance_paise", 0))
        if bal > 0:
            total_outstanding_paise += bal

    fmt_credit = format_inr_from_paise(credit_paise)
    fmt_payment = format_inr_from_paise(payment_paise)
    fmt_cash = format_inr_from_paise(cash_paise)
    fmt_outstanding = format_inr_from_paise(total_outstanding_paise)

    if lang == "en":
        spoken = (
            f"Today's summary: {tx_count} transactions. "
            f"Credit given {fmt_credit}, payments received {fmt_payment}. "
            f"Total pending across {active_customers} active customers is {fmt_outstanding}."
        )
    elif lang == "mr":
        spoken = (
            f"Aajcha hishob: {tx_count} nondi. "
            f"Udhar dile {fmt_credit}, jama zale {fmt_payment}. "
            f"{active_customers} sakriya grahakanchi ekun baki {fmt_outstanding} aahe."
        )
    else:
        spoken = (
            f"Aaj ka hisaab: {tx_count} len-den hue. "
            f"Udhaar diya {fmt_credit}, jama aaya {fmt_payment}. "
            f"{active_customers} grahakon ka kul baaki {fmt_outstanding} hai."
        )

    return DailySummaryResponse(
        date=target_date.isoformat(),
        timezone="Asia/Kolkata",
        credit_given_today_paise=credit_paise,
        formatted_credit_given_today=fmt_credit,
        payments_received_today_paise=payment_paise,
        formatted_payments_received_today=fmt_payment,
        cash_sales_today_paise=cash_paise,
        formatted_cash_sales_today=fmt_cash,
        transaction_count_today=tx_count,
        active_customers_count=active_customers,
        total_outstanding_paise=total_outstanding_paise,
        formatted_total_outstanding=fmt_outstanding,
        spoken_summary=spoken,
    )


def get_daily_summary(
    conn: Any,
    target_date: Optional[date] = None,
    lang: AppLanguage = "hi",
) -> DailySummaryResponse:
    """Query active transactions for an IST calendar day and compute summary totals."""
    resolved_date, start_dt, end_dt = get_ist_day_bounds(target_date)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT type, amount_paise, voided_at, created_at
            FROM transactions
            WHERE voided_at IS NULL
              AND created_at >= %(start_dt)s
              AND created_at < %(end_dt)s;
            """,
            {"start_dt": start_dt, "end_dt": end_dt},
        )
        day_rows = cur.fetchall()

    customers = list_customers_with_balances(conn)
    return calculate_daily_summary_from_rows(day_rows, customers, resolved_date, lang=lang)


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


def get_customer_balance_paise(conn: Any, customer_id: UUID | str) -> int:
    """Calculate a customer's current balance strictly from active ledger entries."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT type, amount_paise, voided_at
            FROM transactions
            WHERE customer_id = %(customer_id)s AND voided_at IS NULL;
            """,
            {"customer_id": str(customer_id)},
        )
        rows = cur.fetchall()
    return calculate_balance_paise(rows)


def _row_to_preview(row: Mapping[str, Any]) -> TargetTransactionPreview:
    amt = int(row["amount_paise"])
    return TargetTransactionPreview(
        id=str(row["id"]),
        customer_id=str(row["customer_id"]) if row.get("customer_id") else None,
        customer_name=row.get("customer_name"),
        type=row["type"],
        amount_paise=amt,
        formatted_amount=format_inr_from_paise(amt),
        created_at=row["created_at"].isoformat(),
    )


def find_target_candidates(
    conn: Any,
    customer_id: Optional[UUID | str] = None,
    amount_paise: Optional[int] = None,
    limit: int = 10,
) -> list[TargetTransactionPreview]:
    """Find active (non-voided) candidate transactions for correction or undo."""
    with conn.cursor() as cur:
        if customer_id is not None and amount_paise is not None:
            cur.execute(
                """
                SELECT t.id, t.customer_id, c.name AS customer_name, t.type, t.amount_paise, t.created_at
                FROM transactions t
                LEFT JOIN customers c ON c.id = t.customer_id
                WHERE t.voided_at IS NULL
                  AND t.customer_id = %(customer_id)s
                  AND t.amount_paise = %(amount_paise)s
                ORDER BY t.created_at DESC
                LIMIT %(limit)s;
                """,
                {"customer_id": str(customer_id), "amount_paise": int(amount_paise), "limit": limit},
            )
        elif customer_id is not None:
            cur.execute(
                """
                SELECT t.id, t.customer_id, c.name AS customer_name, t.type, t.amount_paise, t.created_at
                FROM transactions t
                LEFT JOIN customers c ON c.id = t.customer_id
                WHERE t.voided_at IS NULL AND t.customer_id = %(customer_id)s
                ORDER BY t.created_at DESC
                LIMIT %(limit)s;
                """,
                {"customer_id": str(customer_id), "limit": limit},
            )
        elif amount_paise is not None:
            cur.execute(
                """
                SELECT t.id, t.customer_id, c.name AS customer_name, t.type, t.amount_paise, t.created_at
                FROM transactions t
                LEFT JOIN customers c ON c.id = t.customer_id
                WHERE t.voided_at IS NULL AND t.amount_paise = %(amount_paise)s
                ORDER BY t.created_at DESC
                LIMIT %(limit)s;
                """,
                {"amount_paise": int(amount_paise), "limit": limit},
            )
        else:
            cur.execute(
                """
                SELECT t.id, t.customer_id, c.name AS customer_name, t.type, t.amount_paise, t.created_at
                FROM transactions t
                LEFT JOIN customers c ON c.id = t.customer_id
                WHERE t.voided_at IS NULL
                ORDER BY t.created_at DESC
                LIMIT %(limit)s;
                """,
                {"limit": limit},
            )
        rows = cur.fetchall()
    return [_row_to_preview(r) for r in rows]


def get_last_active_transaction(
    conn: Any,
    customer_id: Optional[UUID | str] = None,
) -> Optional[TargetTransactionPreview]:
    """Return the latest non-voided transaction (optionally scoped to a customer)."""
    candidates = find_target_candidates(conn, customer_id=customer_id, limit=1)
    return candidates[0] if candidates else None


def resolve_target_preview(
    conn: Any,
    intent: str,
    raw_transcript: str,
    customer_id: Optional[UUID | str] = None,
) -> tuple[Optional[TargetTransactionPreview], list[TargetTransactionPreview]]:
    """Resolve an unambiguous target transaction or return candidate list if ambiguous."""
    if intent == "CORRECTION":
        old_paise, _ = extract_correction_amounts(raw_transcript)
        candidates = find_target_candidates(conn, customer_id=customer_id, amount_paise=old_paise)
        if not candidates:
            return None, []
        if len(candidates) == 1:
            return candidates[0], []
        return None, candidates

    # UNDO
    candidates = find_target_candidates(conn, customer_id=customer_id)
    if not candidates:
        return None, []
    lowered = raw_transcript.lower()
    explicit_last = any(tok in lowered for tok in ("pichla", "last", "magil", "पिछला", "मागील"))
    if len(candidates) == 1 or explicit_last:
        return candidates[0], []
    return None, candidates


def get_customer_history(conn: Any, customer_id: UUID) -> Optional[CustomerHistoryResponse]:
    """Fetch customer summary and full append-only history (active, corrected, voided)."""
    summary_dict = get_customer_by_id(conn, customer_id)
    if not summary_dict:
        return None

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                t.id,
                t.type,
                t.amount_paise,
                t.raw_transcript,
                t.created_at,
                t.voided_at,
                t.supersedes_id,
                rep.id AS superseded_by_id
            FROM transactions t
            LEFT JOIN transactions rep ON rep.supersedes_id = t.id
            WHERE t.customer_id = %(customer_id)s
            ORDER BY t.created_at DESC;
            """,
            {"customer_id": str(customer_id)},
        )
        rows = cur.fetchall()

    items: list[CustomerHistoryItem] = []
    for row in rows:
        amt = int(row["amount_paise"])
        if row.get("voided_at") is not None:
            status = "corrected" if row.get("superseded_by_id") else "voided"
        else:
            status = "active"
        items.append(
            CustomerHistoryItem(
                id=str(row["id"]),
                type=row["type"],
                amount_paise=amt,
                formatted_amount=format_inr_from_paise(amt),
                raw_transcript=row["raw_transcript"],
                created_at=row["created_at"].isoformat(),
                voided_at=row["voided_at"].isoformat() if row.get("voided_at") else None,
                supersedes_id=str(row["supersedes_id"]) if row.get("supersedes_id") else None,
                superseded_by_id=str(row["superseded_by_id"]) if row.get("superseded_by_id") else None,
                status=status,
            )
        )

    customer_summary = CustomerSummary(
        id=summary_dict["id"],
        name=summary_dict["name"],
        phone=summary_dict.get("phone"),
        balance_paise=summary_dict["balance_paise"],
        formatted_balance=summary_dict["formatted_balance"],
        transaction_count=summary_dict["transaction_count"],
        last_transaction_type=summary_dict.get("last_transaction_type"),
        last_transaction_amount_paise=summary_dict.get("last_transaction_amount_paise"),
        last_transaction_formatted_amount=summary_dict.get("last_transaction_formatted_amount"),
        last_transaction_at=summary_dict.get("last_transaction_at"),
    )
    return CustomerHistoryResponse(customer=customer_summary, transactions=items)


def _resolve_server_amount_paise(req: ConfirmTransactionRequest) -> int:
    """Recompute exact integer paise on backend; never trust client-calculated totals."""
    if req.intent == "CORRECTION":
        _, new_paise = extract_correction_amounts(req.raw_transcript)
        if new_paise is not None and new_paise > 0:
            return new_paise
    from_transcript = normalize_amount_paise(req.raw_transcript)
    if from_transcript is not None and from_transcript > 0:
        return from_transcript
    if req.amount is not None and req.amount > 0:
        paise_val = rupees_to_paise(req.amount)
        if paise_val > 0:
            return paise_val
    raise LedgerBusinessError("missing_amount")


def _build_spoken_confirmation(
    lang: AppLanguage,
    action: str,
    customer_name: Optional[str],
    formatted_amount: str,
    formatted_balance: Optional[str],
    tx_type: Optional[str],
) -> str:
    if action == "UNDO":
        if lang == "en":
            return (
                f"Last transaction of {formatted_amount} removed. "
                + (f"{customer_name}'s balance is now {formatted_balance}." if customer_name and formatted_balance else "")
            ).strip()
        if lang == "mr":
            return (
                f"Magil {formatted_amount} chi nond radda keli. "
                + (f"{customer_name} yanchi baki aata {formatted_balance} aahe." if customer_name and formatted_balance else "")
            ).strip()
        return (
            f"Pichla {formatted_amount} ka transaction hata diya. "
            + (f"{customer_name} ka naya baaki {formatted_balance} hai." if customer_name and formatted_balance else "")
        ).strip()

    if action == "CORRECT":
        if lang == "en":
            return f"Updated to {formatted_amount}. {customer_name or 'Customer'}'s balance is now {formatted_balance}."
        if lang == "mr":
            return f"Nond badlun {formatted_amount} keli. {customer_name or 'Grahak'} chi baki aata {formatted_balance} aahe."
        return f"Badal kar {formatted_amount} kar diya. {customer_name or ''} ka naya baaki {formatted_balance} hai.".strip()

    if tx_type == CASH_SALE:
        if lang == "en":
            return f"Saved cash sale of {formatted_amount}."
        if lang == "mr":
            return f"{formatted_amount} rokh vikri nondvali."
        return f"{formatted_amount} ki nakad bikri save ho gayi."

    if lang == "en":
        return f"Saved {formatted_amount}. {customer_name}'s updated balance is {formatted_balance}."
    if lang == "mr":
        return f"{formatted_amount} nondavle. {customer_name} yanchi navin baki {formatted_balance} aahe."
    return f"Save ho gaya. {customer_name} ka naya baaki {formatted_balance} hai."


def _build_duplicate_response(conn: Any, audit_row: Mapping[str, Any], lang: AppLanguage) -> ConfirmTransactionResponse:
    tx_id = audit_row.get("replacement_transaction_id") or audit_row.get("target_transaction_id")
    tx_row = None
    batch_rows: list[Mapping[str, Any]] = []
    if tx_id:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT t.id, t.customer_id, c.name AS customer_name, t.type, t.amount_paise, t.batch_id
                FROM transactions t
                LEFT JOIN customers c ON c.id = t.customer_id
                WHERE t.id = %(tx_id)s;
                """,
                {"tx_id": str(tx_id)},
            )
            tx_row = cur.fetchone()
            if tx_row and tx_row.get("batch_id"):
                cur.execute(
                    """
                    SELECT id, type, amount_paise
                    FROM transactions
                    WHERE batch_id = %(batch_id)s
                    ORDER BY created_at ASC;
                    """,
                    {"batch_id": str(tx_row["batch_id"])},
                )
                batch_rows = cur.fetchall()

    amt = sum(int(r["amount_paise"]) for r in batch_rows) if batch_rows else (int(tx_row["amount_paise"]) if tx_row else 0)
    formatted_amt = format_inr_from_paise(amt) if amt else "₹0"
    cust_id = str(tx_row["customer_id"]) if tx_row and tx_row.get("customer_id") else None
    cust_name = tx_row.get("customer_name") if tx_row else None
    bal = get_customer_balance_paise(conn, cust_id) if cust_id else None
    formatted_bal = format_inr_from_paise(bal) if bal is not None else None
    action = audit_row["action"]
    saved_ids = [str(r["id"]) for r in batch_rows] if batch_rows else (
        [str(audit_row["replacement_transaction_id"])] if audit_row.get("replacement_transaction_id") else []
    )

    return ConfirmTransactionResponse(
        status="duplicate_ignored",
        action=action,
        transaction_id=str(audit_row["replacement_transaction_id"]) if audit_row.get("replacement_transaction_id") else None,
        voided_transaction_id=str(audit_row["target_transaction_id"]) if audit_row.get("target_transaction_id") else None,
        customer_id=cust_id,
        customer_name=cust_name,
        customer_created=False,
        transaction_type=tx_row["type"] if tx_row else None,
        amount_paise=amt,
        formatted_amount=formatted_amt,
        balance_paise=bal,
        formatted_balance=formatted_bal,
        batch_id=str(tx_row["batch_id"]) if tx_row and tx_row.get("batch_id") else None,
        saved_transaction_ids=saved_ids,
        spoken_confirmation=_build_spoken_confirmation(
            lang, action, cust_name, formatted_amt, formatted_bal, tx_row["type"] if tx_row else None
        ),
    )


def _lookup_audit_by_idempotency_key(conn: Any, idempotency_key: UUID) -> Optional[dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT action, target_transaction_id, replacement_transaction_id
            FROM audit_logs
            WHERE idempotency_key = %(key)s
            LIMIT 1;
            """,
            {"key": str(idempotency_key)},
        )
        row = cur.fetchone()
    return dict(row) if row else None


def _acquire_customer_advisory_lock(conn: Any, norm_name: str) -> None:
    """Serialize concurrent customer creation for the same normalized name in PostgreSQL."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%(name)s));",
            {"name": norm_name},
        )


def _resolve_customer_for_mutation(
    conn: Any,
    req: ConfirmTransactionRequest,
    required: bool,
) -> tuple[Optional[str], Optional[str], bool]:
    if req.selected_customer_id is not None:
        existing = get_customer_by_id(conn, req.selected_customer_id)
        if not existing:
            raise LedgerBusinessError("customer_not_found")
        return existing["id"], existing["name"], False

    if req.customer_name:
        norm_name = normalize_customer_name(req.customer_name) or req.customer_name.strip().lower()
        _acquire_customer_advisory_lock(conn, norm_name)
        all_customers = list_customers_with_balances(conn)
        status_match, candidates = resolve_customer_match(req.customer_name, all_customers)
        if status_match == "ambiguous":
            raise AmbiguousCustomerError(candidates)
        if status_match == "matched":
            return candidates[0]["id"], candidates[0]["name"], False
        if required:
            created = create_customer_record(conn, req.customer_name, req.raw_transcript)
            return created["id"], created["name"], True
        raise LedgerBusinessError("customer_not_found")

    if required:
        raise LedgerBusinessError("missing_customer")
    return None, None, False


def confirm_transaction(conn: Any, req: ConfirmTransactionRequest) -> ConfirmTransactionResponse:
    """Validate and atomically persist a confirmed transaction, correction, or undo."""
    with conn.transaction():
        # 1. Fast-path duplicate check
        if req.idempotency_key is not None:
            existing_audit = _lookup_audit_by_idempotency_key(conn, req.idempotency_key)
            if existing_audit:
                return _build_duplicate_response(conn, existing_audit, req.language)

        # Savepoint protects against concurrent UniqueViolation races on idempotency_key
        try:
            with conn.transaction():
                return _execute_confirmed_mutation(conn, req)
        except Exception as exc:
            if req.idempotency_key is not None and (
                getattr(exc, "sqlstate", None) == "23505"
                or "unique constraint" in str(exc).lower()
            ):
                existing_audit = _lookup_audit_by_idempotency_key(conn, req.idempotency_key)
                if existing_audit:
                    return _build_duplicate_response(conn, existing_audit, req.language)
                # Supersede uniqueness race (two different requests trying to correct same row)
                raise LedgerBusinessError("already_voided") from exc
            raise


def _execute_confirmed_mutation(conn: Any, req: ConfirmTransactionRequest) -> ConfirmTransactionResponse:
    # 2. UNDO flow (append-only void + audit)
    if req.intent == "UNDO":
        target = _resolve_and_lock_target(conn, req)
        target_id = str(target["id"])
        cust_id = str(target["customer_id"]) if target.get("customer_id") else None
        cust_name = target.get("customer_name")
        amt_paise = int(target["amount_paise"])

        with conn.cursor() as cur:
            cur.execute(
                "UPDATE transactions SET voided_at = NOW() WHERE id = %(id)s AND voided_at IS NULL RETURNING id;",
                {"id": target_id},
            )
            if not cur.fetchone():
                raise LedgerBusinessError("already_voided")
            cur.execute(
                """
                INSERT INTO audit_logs (action, target_transaction_id, raw_transcript, idempotency_key)
                VALUES ('UNDO', %(target_id)s, %(raw_transcript)s, %(idempotency_key)s);
                """,
                {
                    "target_id": target_id,
                    "raw_transcript": req.raw_transcript,
                    "idempotency_key": str(req.idempotency_key) if req.idempotency_key else None,
                },
            )

        bal = get_customer_balance_paise(conn, cust_id) if cust_id else None
        formatted_amt = format_inr_from_paise(amt_paise)
        formatted_bal = format_inr_from_paise(bal) if bal is not None else None
        return ConfirmTransactionResponse(
            status="saved",
            action="UNDO",
            voided_transaction_id=target_id,
            customer_id=cust_id,
            customer_name=cust_name,
            transaction_type=target["type"],
            amount_paise=amt_paise,
            formatted_amount=formatted_amt,
            balance_paise=bal,
            formatted_balance=formatted_bal,
            spoken_confirmation=_build_spoken_confirmation(
                req.language, "UNDO", cust_name, formatted_amt, formatted_bal, target["type"]
            ),
        )

    # 3. CORRECTION flow (append-only void + replacement with supersedes_id + audit)
    if req.intent == "CORRECTION":
        new_amount_paise = _resolve_server_amount_paise(req)
        target = _resolve_and_lock_target(conn, req)
        target_id = str(target["id"])
        cust_id = str(target["customer_id"]) if target.get("customer_id") else None
        cust_name = target.get("customer_name")
        tx_type = target["type"]

        with conn.cursor() as cur:
            cur.execute(
                "UPDATE transactions SET voided_at = NOW() WHERE id = %(id)s AND voided_at IS NULL RETURNING id;",
                {"id": target_id},
            )
            if not cur.fetchone():
                raise LedgerBusinessError("already_voided")
            cur.execute(
                """
                INSERT INTO transactions (customer_id, type, amount_paise, raw_transcript, supersedes_id)
                VALUES (%(customer_id)s, %(type)s, %(amount_paise)s, %(raw_transcript)s, %(supersedes_id)s)
                RETURNING id;
                """,
                {
                    "customer_id": cust_id,
                    "type": tx_type,
                    "amount_paise": new_amount_paise,
                    "raw_transcript": req.raw_transcript,
                    "supersedes_id": target_id,
                },
            )
            new_id = str(cur.fetchone()["id"])
            cur.execute(
                """
                INSERT INTO audit_logs (
                    action, target_transaction_id, replacement_transaction_id, raw_transcript, idempotency_key
                )
                VALUES ('CORRECT', %(target_id)s, %(new_id)s, %(raw_transcript)s, %(idempotency_key)s);
                """,
                {
                    "target_id": target_id,
                    "new_id": new_id,
                    "raw_transcript": req.raw_transcript,
                    "idempotency_key": str(req.idempotency_key) if req.idempotency_key else None,
                },
            )

        bal = get_customer_balance_paise(conn, cust_id) if cust_id else None
        formatted_amt = format_inr_from_paise(new_amount_paise)
        formatted_bal = format_inr_from_paise(bal) if bal is not None else None
        return ConfirmTransactionResponse(
            status="saved",
            action="CORRECT",
            transaction_id=new_id,
            voided_transaction_id=target_id,
            customer_id=cust_id,
            customer_name=cust_name,
            transaction_type=tx_type,
            amount_paise=new_amount_paise,
            formatted_amount=formatted_amt,
            balance_paise=bal,
            formatted_balance=formatted_bal,
            spoken_confirmation=_build_spoken_confirmation(
                req.language, "CORRECT", cust_name, formatted_amt, formatted_bal, tx_type
            ),
        )

    # 3B. MIXED_TRANSACTION flow (atomic multi-entry save with shared batch_id)
    if req.intent == "MIXED_TRANSACTION":
        from voice import parse_mixed_clauses

        parsed_actions, is_ambiguous = parse_mixed_clauses(req.raw_transcript)
        if is_ambiguous:
            raise LedgerBusinessError("ambiguous_mixed_transaction")

        actions: list[tuple[str, int]] = []
        if len(parsed_actions) >= 2:
            actions = parsed_actions
        elif req.mixed_actions and len(req.mixed_actions) >= 2:
            for item in req.mixed_actions:
                amt_p = rupees_to_paise(item.amount)
                if amt_p <= 0:
                    raise LedgerBusinessError("missing_amount")
                actions.append((item.transaction_type, amt_p))
        else:
            raise LedgerBusinessError("ambiguous_mixed_transaction")

        cust_id, cust_name, customer_created = _resolve_customer_for_mutation(
            conn, req, required=True
        )
        batch_id = str(uuid4())
        saved_ids: list[str] = []

        with conn.cursor() as cur:
            for idx, (tx_type, amt_paise) in enumerate(actions):
                cur.execute(
                    """
                    INSERT INTO transactions (customer_id, type, amount_paise, raw_transcript, batch_id)
                    VALUES (%(customer_id)s, %(type)s, %(amount_paise)s, %(raw_transcript)s, %(batch_id)s)
                    RETURNING id;
                    """,
                    {
                        "customer_id": cust_id,
                        "type": tx_type,
                        "amount_paise": amt_paise,
                        "raw_transcript": req.raw_transcript,
                        "batch_id": batch_id,
                    },
                )
                new_tx_id = str(cur.fetchone()["id"])
                saved_ids.append(new_tx_id)
                cur.execute(
                    """
                    INSERT INTO audit_logs (action, replacement_transaction_id, raw_transcript, idempotency_key)
                    VALUES ('CREATE', %(tx_id)s, %(raw_transcript)s, %(idempotency_key)s);
                    """,
                    {
                        "tx_id": new_tx_id,
                        "raw_transcript": req.raw_transcript,
                        "idempotency_key": str(req.idempotency_key) if (idx == 0 and req.idempotency_key) else None,
                    },
                )

        bal = get_customer_balance_paise(conn, cust_id) if cust_id else None
        total_moved_paise = sum(amt for _, amt in actions)
        formatted_amt = format_inr_from_paise(total_moved_paise)
        formatted_bal = format_inr_from_paise(bal) if bal is not None else None
        return ConfirmTransactionResponse(
            status="saved",
            action="CREATE",
            transaction_id=saved_ids[0],
            customer_id=cust_id,
            customer_name=cust_name,
            customer_created=customer_created,
            transaction_type=actions[0][0],
            amount_paise=total_moved_paise,
            formatted_amount=formatted_amt,
            balance_paise=bal,
            formatted_balance=formatted_bal,
            batch_id=batch_id,
            saved_transaction_ids=saved_ids,
            spoken_confirmation=_build_spoken_confirmation(
                req.language, "CREATE", cust_name, formatted_amt, formatted_bal, actions[0][0]
            ),
        )

    # 4. CREATE flow (CREDIT_GIVEN, PAYMENT_RECEIVED, CASH_SALE)
    amount_paise = _resolve_server_amount_paise(req)
    tx_type = req.intent
    cust_id, cust_name, customer_created = _resolve_customer_for_mutation(
        conn, req, required=(tx_type != CASH_SALE)
    )

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO transactions (customer_id, type, amount_paise, raw_transcript)
            VALUES (%(customer_id)s, %(type)s, %(amount_paise)s, %(raw_transcript)s)
            RETURNING id;
            """,
            {
                "customer_id": cust_id,
                "type": tx_type,
                "amount_paise": amount_paise,
                "raw_transcript": req.raw_transcript,
            },
        )
        tx_id = str(cur.fetchone()["id"])
        cur.execute(
            """
            INSERT INTO audit_logs (action, replacement_transaction_id, raw_transcript, idempotency_key)
            VALUES ('CREATE', %(tx_id)s, %(raw_transcript)s, %(idempotency_key)s);
            """,
            {
                "tx_id": tx_id,
                "raw_transcript": req.raw_transcript,
                "idempotency_key": str(req.idempotency_key) if req.idempotency_key else None,
            },
        )

    bal = get_customer_balance_paise(conn, cust_id) if cust_id else None
    formatted_amt = format_inr_from_paise(amount_paise)
    formatted_bal = format_inr_from_paise(bal) if bal is not None else None
    return ConfirmTransactionResponse(
        status="saved",
        action="CREATE",
        transaction_id=tx_id,
        customer_id=cust_id,
        customer_name=cust_name,
        customer_created=customer_created,
        transaction_type=tx_type,
        amount_paise=amount_paise,
        formatted_amount=formatted_amt,
        balance_paise=bal,
        formatted_balance=formatted_bal,
        spoken_confirmation=_build_spoken_confirmation(
            req.language, "CREATE", cust_name, formatted_amt, formatted_bal, tx_type
        ),
    )


def _resolve_and_lock_target(conn: Any, req: ConfirmTransactionRequest) -> dict[str, Any]:
    if req.target_transaction_id is not None:
        return _lock_transaction_by_id(conn, req.target_transaction_id)

    scoped_customer_id: Optional[str] = str(req.selected_customer_id) if req.selected_customer_id else None
    if scoped_customer_id is None and req.customer_name:
        scoped_customer_id, _, _ = _resolve_customer_for_mutation(conn, req, required=False)

    if req.intent == "CORRECTION":
        old_paise, _ = extract_correction_amounts(req.raw_transcript)
        candidates = find_target_candidates(conn, customer_id=scoped_customer_id, amount_paise=old_paise)
        if not candidates:
            raise LedgerBusinessError(
                "matching_transaction_not_found" if old_paise is not None else "no_active_transaction"
            )
        if len(candidates) > 1:
            raise AmbiguousTargetTransactionError(candidates)
        return _lock_transaction_by_id(conn, candidates[0].id)

    # UNDO without explicit target_transaction_id
    candidates = find_target_candidates(conn, customer_id=scoped_customer_id)
    if not candidates:
        raise LedgerBusinessError("no_active_transaction")
    lowered = req.raw_transcript.lower()
    explicit_last = any(tok in lowered for tok in ("pichla", "last", "magil", "पिछला", "मागील"))
    if len(candidates) > 1 and not explicit_last:
        raise AmbiguousTargetTransactionError(candidates)
    return _lock_transaction_by_id(conn, candidates[0].id)


def _lock_transaction_by_id(conn: Any, transaction_id: UUID | str) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT t.id, t.customer_id, c.name AS customer_name, t.type, t.amount_paise, t.voided_at
            FROM transactions t
            LEFT JOIN customers c ON c.id = t.customer_id
            WHERE t.id = %(id)s
            FOR UPDATE OF t;
            """,
            {"id": str(transaction_id)},
        )
        row = cur.fetchone()

    if not row:
        raise LedgerBusinessError("no_active_transaction")
    if row.get("voided_at") is not None:
        raise LedgerBusinessError("already_voided")
    return dict(row)
