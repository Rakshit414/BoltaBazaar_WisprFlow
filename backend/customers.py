"""Customer name normalization, fuzzy candidate matching, and PostgreSQL queries."""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any, Iterable, Mapping, Optional
from uuid import UUID

from utils import format_inr_from_paise, normalize_customer_name


def match_customer_candidates(
    spoken_name: str,
    customers: Iterable[Mapping[str, Any]],
    threshold: float = 0.72,
) -> list[dict[str, Any]]:
    """Return matching customer records ordered by best normalized similarity."""
    query = normalize_customer_name(spoken_name)
    if not query:
        return []

    matches: list[tuple[float, dict[str, Any]]] = []
    for customer in customers:
        candidates = [
            customer.get("normalized_name")
            or normalize_customer_name(customer.get("name", ""))
        ]
        for alias in customer.get("aliases") or []:
            candidates.append(normalize_customer_name(alias))

        best_score = 0.0
        for candidate in candidates:
            if not candidate:
                continue
            if candidate == query:
                best_score = 1.0
                break
            candidate_tokens = candidate.split()
            if query in candidate_tokens:
                best_score = max(best_score, 0.9)
            else:
                ratio = SequenceMatcher(None, query, candidate).ratio()
                best_score = max(best_score, ratio)

        if best_score >= threshold:
            matches.append((best_score, dict(customer)))

    matches.sort(key=lambda item: (-item[0], str(item[1].get("name", "")).lower()))
    return [item[1] for item in matches]


def resolve_customer_match(
    spoken_name: str,
    customers: Iterable[Mapping[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    """Classify customer match into exact/unique ('matched'), multiple ('ambiguous'), or 'none'."""
    query = normalize_customer_name(spoken_name)
    if not query:
        return "none", []

    candidates = match_customer_candidates(spoken_name, customers)
    if not candidates:
        return "none", []

    exact_matches = [
        c for c in candidates
        if (c.get("normalized_name") or normalize_customer_name(c.get("name", ""))) == query
    ]
    if len(exact_matches) == 1:
        return "matched", exact_matches
    if len(exact_matches) > 1:
        return "ambiguous", exact_matches

    if len(candidates) == 1:
        return "matched", candidates
    return "ambiguous", candidates


def list_customers_with_balances(conn: Any, search_query: Optional[str] = None) -> list[dict[str, Any]]:
    """Fetch customers with computed active ledger balances and latest active transaction info."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                c.id,
                c.name,
                c.normalized_name,
                c.aliases,
                c.phone,
                c.created_at,
                COALESCE(SUM(
                    CASE
                        WHEN t.voided_at IS NULL AND t.type = 'CREDIT_GIVEN' THEN t.amount_paise
                        WHEN t.voided_at IS NULL AND t.type = 'PAYMENT_RECEIVED' THEN -t.amount_paise
                        ELSE 0
                    END
                ), 0)::BIGINT AS balance_paise,
                COUNT(t.id) FILTER (WHERE t.voided_at IS NULL)::INT AS transaction_count,
                latest.type AS last_transaction_type,
                latest.amount_paise AS last_transaction_amount_paise,
                latest.created_at AS last_transaction_at
            FROM customers c
            LEFT JOIN transactions t ON t.customer_id = c.id
            LEFT JOIN LATERAL (
                SELECT lt.type, lt.amount_paise, lt.created_at
                FROM transactions lt
                WHERE lt.customer_id = c.id AND lt.voided_at IS NULL
                ORDER BY lt.created_at DESC
                LIMIT 1
            ) latest ON TRUE
            GROUP BY
                c.id, c.name, c.normalized_name, c.aliases, c.phone, c.created_at,
                latest.type, latest.amount_paise, latest.created_at
            ORDER BY COALESCE(latest.created_at, c.created_at) DESC, c.name ASC;
            """
        )
        rows = [dict(r) for r in cur.fetchall()]

    if search_query and search_query.strip():
        q_norm = normalize_customer_name(search_query)
        q_raw = search_query.strip().lower()
        filtered = []
        for row in rows:
            haystack = " ".join([row["name"].lower(), row["normalized_name"], *(row.get("aliases") or [])])
            if (q_norm and q_norm in haystack) or q_raw in haystack:
                filtered.append(row)
        rows = filtered

    for row in rows:
        bal = int(row["balance_paise"])
        row["id"] = str(row["id"])
        row["balance_paise"] = bal
        row["formatted_balance"] = format_inr_from_paise(bal)
        if row.get("last_transaction_amount_paise") is not None:
            amt = int(row["last_transaction_amount_paise"])
            row["last_transaction_amount_paise"] = amt
            row["last_transaction_formatted_amount"] = format_inr_from_paise(amt)
        else:
            row["last_transaction_formatted_amount"] = None
        row["last_transaction_at"] = (
            row["last_transaction_at"].isoformat() if row.get("last_transaction_at") else None
        )
    return rows


def get_customer_by_id(conn: Any, customer_id: UUID) -> Optional[dict[str, Any]]:
    """Fetch a single customer and its computed balance."""
    rows = list_customers_with_balances(conn)
    target = str(customer_id)
    for row in rows:
        if row["id"] == target:
            return row
    return None


def update_customer_phone(conn: Any, customer_id: UUID, normalized_phone: str) -> Optional[dict[str, Any]]:
    """Persist a validated phone number for an existing customer."""
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE customers
                SET phone = %(phone)s
                WHERE id = %(id)s
                RETURNING id, name, phone;
                """,
                {"id": str(customer_id), "phone": normalized_phone},
            )
            row = cur.fetchone()
    if not row:
        return None
    return get_customer_by_id(conn, customer_id)


def create_customer_record(conn: Any, display_name: str, raw_transcript: str) -> dict[str, Any]:
    """Insert a new customer inside an active transaction and record an audit log entry."""
    clean_display = display_name.strip()
    norm_name = normalize_customer_name(clean_display) or clean_display.lower()
    canonical_name = " ".join(part.capitalize() for part in norm_name.split()) or clean_display
    aliases = [clean_display] if clean_display.lower() != norm_name else []

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO customers (name, normalized_name, aliases)
            VALUES (%(name)s, %(normalized_name)s, %(aliases)s)
            RETURNING id, name, normalized_name, aliases, created_at;
            """,
            {
                "name": canonical_name,
                "normalized_name": norm_name,
                "aliases": aliases,
            },
        )
        customer = dict(cur.fetchone())
        cur.execute(
            """
            INSERT INTO audit_logs (action, raw_transcript)
            VALUES ('CREATE_CUSTOMER', %(raw_transcript)s);
            """,
            {"raw_transcript": raw_transcript},
        )
    customer["id"] = str(customer["id"])
    return customer
