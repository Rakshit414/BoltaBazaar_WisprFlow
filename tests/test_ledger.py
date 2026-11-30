import copy
import os
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import pytest
from fastapi.testclient import TestClient

import main
from customers import match_customer_candidates
from ledger import (
    AmbiguousCustomerError,
    calculate_balance_paise,
    confirm_transaction,
    get_customer_history,
    preview_balance_after_paise,
)
from schemas import ConfirmTransactionRequest
from utils import normalize_customer_name


# ---------------------------------------------------------------------------
# In-memory relational harness (for unit/API verification without live PG)
# ---------------------------------------------------------------------------

class InMemoryDB:
    def __init__(self):
        self.customers = []
        self.transactions = []
        self.audit_logs = []
        self._clock = datetime(2026, 11, 27, 12, 0, 0, tzinfo=timezone.utc)

    def next_ts(self) -> datetime:
        self._clock = self._clock + timedelta(seconds=1)
        return self._clock


class FakeCursor:
    def __init__(self, db: InMemoryDB):
        self.db = db
        self._results = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, sql: str, params=None):
        params = params or {}
        q = " ".join(sql.strip().split())

        if "FROM customers c" in q and "LEFT JOIN LATERAL" in q:
            rows = []
            for c in self.db.customers:
                txs = [t for t in self.db.transactions if str(t.get("customer_id")) == str(c["id"])]
                active = [t for t in txs if t["voided_at"] is None]
                bal = calculate_balance_paise(active)
                active_sorted = sorted(active, key=lambda x: x["created_at"], reverse=True)
                latest = active_sorted[0] if active_sorted else None
                rows.append(
                    {
                        "id": c["id"],
                        "name": c["name"],
                        "normalized_name": c["normalized_name"],
                        "aliases": list(c["aliases"]),
                        "phone": c.get("phone"),
                        "created_at": c["created_at"],
                        "balance_paise": bal,
                        "transaction_count": len(active),
                        "last_transaction_type": latest["type"] if latest else None,
                        "last_transaction_amount_paise": latest["amount_paise"] if latest else None,
                        "last_transaction_at": latest["created_at"] if latest else None,
                    }
                )
            rows.sort(
                key=lambda r: (r["last_transaction_at"] or r["created_at"]),
                reverse=True,
            )
            self._results = rows
            return

        if q.startswith("SELECT pg_advisory_xact_lock"):
            self._results = [{"pg_advisory_xact_lock": None}]
            return

        if q.startswith("SELECT action, target_transaction_id, replacement_transaction_id FROM audit_logs"):
            key = params.get("key")
            self._results = [
                a for a in self.db.audit_logs if str(a.get("idempotency_key")) == str(key)
            ][:1]
            return

        if q.startswith("SELECT t.id, t.customer_id, c.name AS customer_name, t.type, t.amount_paise, t.batch_id FROM transactions t"):
            tx_id = params.get("tx_id")
            self._results = [self._join_tx(t) for t in self.db.transactions if str(t["id"]) == str(tx_id)]
            return

        if q.startswith("SELECT id, type, amount_paise FROM transactions WHERE batch_id"):
            bid = str(params["batch_id"])
            rows = [t for t in self.db.transactions if str(t.get("batch_id")) == bid]
            rows.sort(key=lambda x: x["created_at"])
            self._results = rows
            return

        if q.startswith("SELECT type, amount_paise, voided_at, created_at FROM transactions"):
            start_dt = params["start_dt"]
            end_dt = params["end_dt"]
            self._results = [
                t for t in self.db.transactions
                if t["voided_at"] is None and start_dt <= t["created_at"] < end_dt
            ]
            return

        if q.startswith("SELECT type, amount_paise, voided_at FROM transactions"):
            cid = str(params["customer_id"])
            self._results = [
                t for t in self.db.transactions
                if str(t["customer_id"]) == cid and t["voided_at"] is None
            ]
            return

        if "FROM transactions t" in q and "WHERE t.voided_at IS NULL" in q:
            cid = params.get("customer_id")
            amt = params.get("amount_paise")
            limit = int(params.get("limit", 10))
            active = [t for t in self.db.transactions if t["voided_at"] is None]
            if cid is not None:
                active = [t for t in active if str(t["customer_id"]) == str(cid)]
            if amt is not None:
                active = [t for t in active if int(t["amount_paise"]) == int(amt)]
            active.sort(key=lambda x: x["created_at"], reverse=True)
            self._results = [self._join_tx(t) for t in active[:limit]]
            return

        if "FROM transactions t" in q and "WHERE t.id = %(id)s" in q:
            tid = str(params["id"])
            matched = [t for t in self.db.transactions if str(t["id"]) == tid]
            self._results = [self._join_tx(matched[0])] if matched else []
            return

        if "FROM transactions t" in q and "LEFT JOIN transactions rep" in q:
            cid = str(params["customer_id"])
            rows = [t for t in self.db.transactions if str(t["customer_id"]) == cid]
            rows.sort(key=lambda x: x["created_at"], reverse=True)
            out = []
            for t in rows:
                rep = next((r for r in self.db.transactions if str(r.get("supersedes_id")) == str(t["id"])), None)
                item = dict(t)
                item["superseded_by_id"] = rep["id"] if rep else None
                out.append(item)
            self._results = out
            return

        if q.startswith("INSERT INTO customers"):
            new_c = {
                "id": uuid4(),
                "name": params["name"],
                "normalized_name": params["normalized_name"],
                "aliases": list(params.get("aliases") or []),
                "phone": None,
                "created_at": self.db.next_ts(),
            }
            self.db.customers.append(new_c)
            self._results = [dict(new_c)]
            return

        if q.startswith("INSERT INTO transactions"):
            sup_id = params.get("supersedes_id")
            if sup_id is not None:
                for existing_tx in self.db.transactions:
                    if str(existing_tx.get("supersedes_id")) == str(sup_id):
                        raise RuntimeError("duplicate key value violates unique constraint idx_transactions_single_replacement")
            new_t = {
                "id": uuid4(),
                "customer_id": params.get("customer_id"),
                "type": params["type"],
                "amount_paise": int(params["amount_paise"]),
                "raw_transcript": params["raw_transcript"],
                "created_at": self.db.next_ts(),
                "voided_at": None,
                "supersedes_id": sup_id,
                "batch_id": params.get("batch_id"),
            }
            self.db.transactions.append(new_t)
            self._results = [{"id": new_t["id"]}]
            return

        if q.startswith("UPDATE customers SET phone"):
            cid = str(params["id"])
            for c in self.db.customers:
                if str(c["id"]) == cid:
                    c["phone"] = params["phone"]
                    self._results = [dict(c)]
                    return
            self._results = []
            return

        if q.startswith("UPDATE transactions SET voided_at = NOW()"):
            tid = str(params["id"])
            updated = []
            for t in self.db.transactions:
                if str(t["id"]) == tid and t["voided_at"] is None:
                    t["voided_at"] = self.db.next_ts()
                    updated.append({"id": t["id"]})
            self._results = updated
            return

        if q.startswith("INSERT INTO audit_logs"):
            # Enforce unique idempotency_key constraint
            key = params.get("idempotency_key")
            if key is not None:
                for existing in self.db.audit_logs:
                    if str(existing.get("idempotency_key")) == str(key):
                        raise RuntimeError("duplicate key value violates unique constraint")
            if "VALUES ('CREATE_CUSTOMER'" in q:
                action = "CREATE_CUSTOMER"
            elif "VALUES ('CREATE'" in q:
                action = "CREATE"
            elif "VALUES ('CORRECT'" in q:
                action = "CORRECT"
            elif "VALUES ('UNDO'" in q:
                action = "UNDO"
            else:
                raise AssertionError(f"Unexpected audit SQL: {q}")

            self.db.audit_logs.append(
                {
                    "id": uuid4(),
                    "action": action,
                    "target_transaction_id": params.get("target_id"),
                    "replacement_transaction_id": params.get("tx_id") or params.get("new_id"),
                    "raw_transcript": params.get("raw_transcript"),
                    "idempotency_key": key,
                    "created_at": self.db.next_ts(),
                }
            )
            self._results = []
            return

        raise AssertionError(f"Unhandled SQL in test harness: {q}")

    def _join_tx(self, tx):
        cust = next((c for c in self.db.customers if str(c["id"]) == str(tx.get("customer_id"))), None)
        out = dict(tx)
        out["customer_name"] = cust["name"] if cust else None
        return out

    def fetchall(self):
        return list(self._results)

    def fetchone(self):
        return self._results[0] if self._results else None


class FakeConnection:
    def __init__(self, db: InMemoryDB):
        self.db = db

    def cursor(self):
        return FakeCursor(self.db)

    @contextmanager
    def transaction(self):
        snap_c = copy.deepcopy(self.db.customers)
        snap_t = copy.deepcopy(self.db.transactions)
        snap_a = copy.deepcopy(self.db.audit_logs)
        try:
            yield
        except Exception:
            # Atomic rollback on any error inside transaction
            self.db.customers = snap_c
            self.db.transactions = snap_t
            self.db.audit_logs = snap_a
            raise


# ---------------------------------------------------------------------------
# Day 1 tests (preserved intact)
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Day 2 tests (using FakeConnection relational harness & FastAPI TestClient)
# ---------------------------------------------------------------------------

def _wire_fake_db(monkeypatch):
    db = InMemoryDB()

    @contextmanager
    def _fake_get_connection(connect_timeout: int = 3):
        yield FakeConnection(db)

    monkeypatch.setattr(main, "check_db_health", lambda: (True, "connected_test_harness"))
    monkeypatch.setattr(main, "get_connection", _fake_get_connection)
    return db


def test_parse_does_not_mutate_db_and_customer_created_only_after_confirm(monkeypatch):
    db = _wire_fake_db(monkeypatch)
    client = TestClient(main.app)

    # Parse only -> 0 customers, 0 transactions, 0 audit logs
    parse_res = client.post(
        "/api/voice/parse",
        json={"transcript": "Verma ji ne 500 udhaar liye."},
    )
    assert parse_res.status_code == 200
    draft = parse_res.json()
    assert draft["db_mutated"] is False
    assert len(db.customers) == 0
    assert len(db.transactions) == 0
    assert len(db.audit_logs) == 0

    # Explicit confirm -> creates customer + CREDIT_GIVEN + audit logs
    confirm_res = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CREDIT_GIVEN",
            "raw_transcript": "Verma ji ne 500 udhaar liye.",
            "customer_name": draft["extraction"]["customer_name"],
            "amount": draft["extraction"]["amount"],
            "idempotency_key": draft["draft_id"],
            "language": "hi",
        },
    )
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["status"] == "saved"
    assert body["customer_created"] is True
    assert body["customer_name"] == "Verma"
    assert body["amount_paise"] == 50000
    assert body["balance_paise"] == 50000
    assert body["formatted_balance"] == "₹500"
    assert len(db.customers) == 1
    assert len(db.transactions) == 1
    assert [a["action"] for a in db.audit_logs] == ["CREATE_CUSTOMER", "CREATE"]


def test_payment_reuses_existing_customer_and_cash_sale_excludes_udhaar(monkeypatch):
    db = _wire_fake_db(monkeypatch)
    client = TestClient(main.app)

    # Credit ₹500 to Gupta ji
    c1 = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CREDIT_GIVEN",
            "raw_transcript": "Gupta ji ne 500 udhaar liye.",
            "customer_name": "Gupta ji",
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert c1.status_code == 200
    gupta_id = c1.json()["customer_id"]

    # Payment ₹300 from Gupta -> reuses same customer record, balance becomes ₹200
    p1 = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "PAYMENT_RECEIVED",
            "raw_transcript": "Gupta ji ne 300 rupaye diye.",
            "customer_name": "Gupta",
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert p1.status_code == 200
    assert p1.json()["customer_created"] is False
    assert p1.json()["customer_id"] == gupta_id
    assert p1.json()["balance_paise"] == 20000

    # Cash sale ₹400 for Gupta -> must NOT increase udhaar (stays ₹200)
    cs = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CASH_SALE",
            "raw_transcript": "Gupta ji 400 cash sale.",
            "customer_name": "Gupta ji",
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert cs.status_code == 200
    assert cs.json()["balance_paise"] == 20000

    # Customers list & history reflect real active records
    custs = client.get("/api/customers").json()
    assert len(custs) == 1
    assert custs[0]["balance_paise"] == 20000
    assert custs[0]["formatted_balance"] == "₹200"

    hist = client.get(f"/api/customers/{gupta_id}/history").json()
    assert len(hist["transactions"]) == 3


def test_duplicate_confirmation_protection_with_idempotency_key(monkeypatch):
    db = _wire_fake_db(monkeypatch)
    client = TestClient(main.app)

    idem = str(uuid4())
    payload = {
        "intent": "CREDIT_GIVEN",
        "raw_transcript": "Verma ji ne 250 udhaar liye.",
        "customer_name": "Verma ji",
        "idempotency_key": idem,
        "language": "hi",
    }
    first = client.post("/api/transactions/confirm", json=payload)
    second = client.post("/api/transactions/confirm", json=payload)

    assert first.status_code == 200
    assert first.json()["status"] == "saved"
    assert second.status_code == 200
    assert second.json()["status"] == "duplicate_ignored"
    assert len(db.transactions) == 1
    assert second.json()["balance_paise"] == 25000


def test_ambiguous_customer_returns_candidates_and_does_not_guess(monkeypatch):
    db = _wire_fake_db(monkeypatch)
    ramesh_id = uuid4()
    suresh_id = uuid4()
    db.customers.extend(
        [
            {
                "id": ramesh_id,
                "name": "Ramesh Sharma",
                "normalized_name": normalize_customer_name("Ramesh Sharma"),
                "aliases": [],
                "created_at": db.next_ts(),
            },
            {
                "id": suresh_id,
                "name": "Suresh Sharma",
                "normalized_name": normalize_customer_name("Suresh Sharma"),
                "aliases": [],
                "created_at": db.next_ts(),
            },
        ]
    )

    client = TestClient(main.app)

    # Parse detects ambiguity without choosing randomly
    parsed = client.post(
        "/api/voice/parse",
        json={"transcript": "Sharma ji ne 500 udhaar liye."},
    )
    assert parsed.status_code == 200
    p_body = parsed.json()
    assert p_body["disambiguation_required"] is True
    assert p_body["requires_confirmation"] is False
    assert [c["name"] for c in p_body["customer_candidates"]] == ["Ramesh Sharma", "Suresh Sharma"]

    # Confirm without selected_customer_id returns 409 with candidates, writes 0 transactions
    conflict = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CREDIT_GIVEN",
            "raw_transcript": "Sharma ji ne 500 udhaar liye.",
            "customer_name": "Sharma ji",
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert conflict.status_code == 409
    assert len(db.transactions) == 0

    # Confirm with selected_customer_id saves cleanly to Ramesh Sharma
    ok = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CREDIT_GIVEN",
            "raw_transcript": "Sharma ji ne 500 udhaar liye.",
            "selected_customer_id": str(ramesh_id),
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert ok.status_code == 200
    assert ok.json()["customer_name"] == "Ramesh Sharma"
    assert ok.json()["balance_paise"] == 50000


def test_correction_and_undo_are_append_only_with_audit_logs(monkeypatch):
    db = _wire_fake_db(monkeypatch)
    client = TestClient(main.app)

    # 1. Create ₹500 credit
    created = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CREDIT_GIVEN",
            "raw_transcript": "Verma ji ne 500 udhaar liye.",
            "customer_name": "Verma ji",
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    ).json()
    orig_tx_id = created["transaction_id"]
    cust_id = created["customer_id"]

    # 2. Correction: "500 nahi, 50 rupaye the."
    corrected = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CORRECTION",
            "raw_transcript": "500 nahi, 50 rupaye the.",
            "target_transaction_id": orig_tx_id,
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert corrected.status_code == 200
    c_body = corrected.json()
    assert c_body["action"] == "CORRECT"
    assert c_body["voided_transaction_id"] == orig_tx_id
    assert c_body["amount_paise"] == 5000
    assert c_body["balance_paise"] == 5000
    assert len(db.transactions) == 2  # Original preserved, never deleted!
    assert db.transactions[0]["voided_at"] is not None
    assert str(db.transactions[1]["supersedes_id"]) == orig_tx_id
    assert db.audit_logs[-1]["action"] == "CORRECT"

    # 3. Undo the corrected ₹50 transaction
    undone = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "UNDO",
            "raw_transcript": "Ruko, pichla transaction hata do.",
            "target_transaction_id": c_body["transaction_id"],
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert undone.status_code == 200
    u_body = undone.json()
    assert u_body["action"] == "UNDO"
    assert u_body["balance_paise"] == 0
    assert len(db.transactions) == 2  # Still append-only, nothing hard-deleted
    assert db.audit_logs[-1]["action"] == "UNDO"

    # History shows corrected + voided status accurately
    hist = get_customer_history(FakeConnection(db), created["customer_id"])
    assert hist is not None
    statuses = [item.status for item in hist.transactions]
    assert statuses == ["voided", "corrected"]


def test_atomic_rollback_on_failure_leaves_ledger_untouched():
    db = InMemoryDB()
    conn = FakeConnection(db)

    # First save succeeds
    confirm_transaction(
        conn,
        ConfirmTransactionRequest(
            intent="CREDIT_GIVEN",
            raw_transcript="Verma ji ne 100 udhaar liye.",
            customer_name="Verma ji",
            idempotency_key=uuid4(),
        ),
    )
    assert len(db.transactions) == 1
    assert len(db.audit_logs) == 2

    # Inject a failing audit step inside a transaction to verify rollback
    orig_customers = len(db.customers)
    orig_txs = len(db.transactions)
    with pytest.raises(RuntimeError):
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO customers (name, normalized_name, aliases) VALUES (%(name)s, %(normalized_name)s, %(aliases)s);",
                    {"name": "Rollback Test", "normalized_name": "rollback test", "aliases": []},
                )
            raise RuntimeError("Simulated DB write failure")

    assert len(db.customers) == orig_customers
    assert len(db.transactions) == orig_txs


def test_targeted_correction_customer_scoped_undo_and_double_void_rejection(monkeypatch):
    db = _wire_fake_db(monkeypatch)
    client = TestClient(main.app)

    # Create Gupta ₹500 credit, then Verma ₹300 payment (Verma is globally newer!)
    g_res = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CREDIT_GIVEN",
            "raw_transcript": "Gupta ji ne 500 udhaar liye.",
            "customer_name": "Gupta ji",
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    ).json()
    v_res = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "PAYMENT_RECEIVED",
            "raw_transcript": "Verma ji ne 300 rupaye diye.",
            "customer_name": "Verma ji",
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    ).json()

    # Mismatched correction amount (Verma had ₹300, not ₹999) must NOT modify Verma's ₹300
    bad_corr = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CORRECTION",
            "raw_transcript": "Verma ji ke 999 ko 50 kar do.",
            "customer_name": "Verma ji",
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert bad_corr.status_code == 400
    assert bad_corr.json()["error"]["code"] == "matching_transaction_not_found"

    # Targeted correction on Verma's ₹300 payment -> ₹50, preserving Verma & PAYMENT_RECEIVED
    p_corr = client.post(
        "/api/voice/parse",
        json={"transcript": "Verma ji ke 300 ko 50 kar do."},
    ).json()
    assert p_corr["target_transaction"]["id"] == v_res["transaction_id"]
    c_corr = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CORRECTION",
            "raw_transcript": "Verma ji ke 300 ko 50 kar do.",
            "customer_name": "Verma ji",
            "selected_customer_id": v_res["customer_id"],
            "target_transaction_id": p_corr["target_transaction"]["id"],
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert c_corr.status_code == 200
    assert c_corr.json()["customer_id"] == v_res["customer_id"]
    assert c_corr.json()["transaction_type"] == "PAYMENT_RECEIVED"
    assert c_corr.json()["amount_paise"] == 5000

    # Voided original Verma ₹300 cannot be corrected or undone again
    re_void = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "UNDO",
            "raw_transcript": "Ruko, pichla transaction hata do.",
            "target_transaction_id": v_res["transaction_id"],
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert re_void.status_code == 400
    assert re_void.json()["error"]["code"] == "already_voided"

    # Customer-scoped undo: "Gupta ji ki last entry hata do." voids Gupta's ₹500, NOT Verma's ₹50
    p_undo = client.post(
        "/api/voice/parse",
        json={"transcript": "Gupta ji ki last entry hata do."},
    ).json()
    assert p_undo["target_transaction"]["id"] == g_res["transaction_id"]
    c_undo = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "UNDO",
            "raw_transcript": "Gupta ji ki last entry hata do.",
            "customer_name": "Gupta ji",
            "selected_customer_id": g_res["customer_id"],
            "target_transaction_id": p_undo["target_transaction"]["id"],
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert c_undo.status_code == 200
    assert c_undo.json()["voided_transaction_id"] == g_res["transaction_id"]
    assert c_undo.json()["balance_paise"] == 0


def test_ambiguous_target_transaction_requires_selection(monkeypatch):
    db = _wire_fake_db(monkeypatch)
    client = TestClient(main.app)

    # Create two separate ₹500 credit entries for Gupta
    tx1 = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CREDIT_GIVEN",
            "raw_transcript": "Gupta ji ne 500 udhaar liye.",
            "customer_name": "Gupta ji",
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    ).json()
    tx2 = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CREDIT_GIVEN",
            "raw_transcript": "Gupta ji ne 500 udhaar liye.",
            "customer_name": "Gupta ji",
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    ).json()

    parsed = client.post(
        "/api/voice/parse",
        json={"transcript": "Gupta ji ke 500 ko 50 kar do."},
    ).json()
    assert parsed["target_disambiguation_required"] is True
    assert parsed["requires_confirmation"] is False
    assert len(parsed["target_candidates"]) == 2

    # Confirming without target_transaction_id returns 409 instead of guessing
    conflict = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CORRECTION",
            "raw_transcript": "Gupta ji ke 500 ko 50 kar do.",
            "selected_customer_id": tx1["customer_id"],
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert conflict.status_code == 409
    assert len(conflict.json()["target_candidates"]) == 2

    # Confirming with explicit target_transaction_id=tx1 succeeds cleanly
    ok = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CORRECTION",
            "raw_transcript": "Gupta ji ke 500 ko 50 kar do.",
            "selected_customer_id": tx1["customer_id"],
            "target_transaction_id": tx1["transaction_id"],
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert ok.status_code == 200
    assert ok.json()["voided_transaction_id"] == tx1["transaction_id"]
    assert ok.json()["balance_paise"] == 55000  # 500 (tx2) + 50 (corrected tx1)


def test_idempotency_race_unique_violation_recovers_cleanly(monkeypatch):
    import ledger as ledger_mod

    db = InMemoryDB()
    conn = FakeConnection(db)
    idem = uuid4()

    # Pre-save the winning concurrent transaction with the same idempotency_key
    first = confirm_transaction(
        conn,
        ConfirmTransactionRequest(
            intent="CREDIT_GIVEN",
            raw_transcript="Verma ji ne 500 udhaar liye.",
            customer_name="Verma ji",
            idempotency_key=idem,
        ),
    )
    assert first.status == "saved"

    # Simulate a racing second request whose initial fast-path lookup missed before commit
    orig_lookup = ledger_mod._lookup_audit_by_idempotency_key
    calls = {"n": 0}

    def racing_lookup(c, key):
        calls["n"] += 1
        if calls["n"] == 1:
            return None  # Simulate stale pre-commit snapshot
        return orig_lookup(c, key)

    monkeypatch.setattr(ledger_mod, "_lookup_audit_by_idempotency_key", racing_lookup)

    second = confirm_transaction(
        conn,
        ConfirmTransactionRequest(
            intent="CREDIT_GIVEN",
            raw_transcript="Verma ji ne 500 udhaar liye.",
            customer_name="Verma ji",
            idempotency_key=idem,
        ),
    )
    assert second.status == "duplicate_ignored"
    assert second.transaction_id == first.transaction_id
    assert len(db.transactions) == 1


def test_daily_summary_ist_boundaries_voided_exclusion_and_voice_query(monkeypatch):
    from datetime import date
    from zoneinfo import ZoneInfo

    db = _wire_fake_db(monkeypatch)
    ist = ZoneInfo("Asia/Kolkata")
    # Put one transaction just before IST midnight (2026-11-26 23:59 IST)
    # and two transactions inside 2026-11-27 IST, plus one voided entry.
    c_id = uuid4()
    db.customers.append(
        {
            "id": c_id,
            "name": "Sharma",
            "normalized_name": "sharma",
            "aliases": [],
            "phone": None,
            "created_at": datetime(2026, 11, 26, 18, 0, tzinfo=ist),
        }
    )
    db.transactions.extend(
        [
            {
                "id": uuid4(),
                "customer_id": c_id,
                "type": "CREDIT_GIVEN",
                "amount_paise": 100000,  # Previous IST day (₹1,000)
                "raw_transcript": "prev day",
                "created_at": datetime(2026, 11, 26, 18, 29, tzinfo=timezone.utc),  # 23:59 IST on 26th
                "voided_at": None,
                "supersedes_id": None,
                "batch_id": None,
            },
            {
                "id": uuid4(),
                "customer_id": c_id,
                "type": "CREDIT_GIVEN",
                "amount_paise": 50000,  # Today IST (2026-11-26 18:35 UTC = 2026-11-27 00:05 IST)
                "raw_transcript": "today morning ist",
                "created_at": datetime(2026, 11, 26, 18, 35, tzinfo=timezone.utc),
                "voided_at": None,
                "supersedes_id": None,
                "batch_id": None,
            },
            {
                "id": uuid4(),
                "customer_id": c_id,
                "type": "PAYMENT_RECEIVED",
                "amount_paise": 20000,  # Today IST (₹200)
                "raw_transcript": "today payment",
                "created_at": datetime(2026, 11, 27, 10, 0, tzinfo=ist),
                "voided_at": None,
                "supersedes_id": None,
                "batch_id": None,
            },
            {
                "id": uuid4(),
                "customer_id": c_id,
                "type": "CREDIT_GIVEN",
                "amount_paise": 99900,  # Voided today -> excluded
                "raw_transcript": "voided today",
                "created_at": datetime(2026, 11, 27, 11, 0, tzinfo=ist),
                "voided_at": datetime(2026, 11, 27, 11, 5, tzinfo=ist),
                "supersedes_id": None,
                "batch_id": None,
            },
        ]
    )

    client = TestClient(main.app)
    res = client.get("/api/summary/daily", params={"date": "2026-11-27", "language": "en"})
    assert res.status_code == 200
    body = res.json()
    assert body["date"] == "2026-11-27"
    assert body["timezone"] == "Asia/Kolkata"
    assert body["credit_given_today_paise"] == 50000
    assert body["payments_received_today_paise"] == 20000
    assert body["transaction_count_today"] == 2
    assert body["active_customers_count"] == 1
    # Total outstanding across all days = 1000 + 500 - 200 = ₹1,300
    assert body["total_outstanding_paise"] == 130000
    assert body["formatted_total_outstanding"] == "₹1,300"

    # Voice query "Aaj ka hisaab batao" (using monkeypatched IST date)
    import ledger as ledger_mod

    monkeypatch.setattr(
        ledger_mod,
        "get_ist_day_bounds",
        lambda target_date=None: (
            date(2026, 11, 27),
            datetime(2026, 11, 27, 0, 0, tzinfo=ist),
            datetime(2026, 11, 28, 0, 0, tzinfo=ist),
        ),
    )
    v_res = client.post("/api/voice/parse", json={"transcript": "Aaj ka hisaab batao"})
    assert v_res.status_code == 200
    v_body = v_res.json()
    assert v_body["extraction"]["intent"] == "DAILY_SUMMARY"
    assert v_body["db_mutated"] is False
    assert v_body["daily_summary"]["credit_given_today_paise"] == 50000
    assert "₹500" in v_body["readback_text"]


def test_mixed_transaction_atomic_save_ambiguity_and_rollback(monkeypatch):
    db = _wire_fake_db(monkeypatch)
    client = TestClient(main.app)

    transcript = "Gupta ji ko 500 ka maal diya aur unhone 200 diye."
    parsed = client.post("/api/voice/parse", json={"transcript": transcript})
    assert parsed.status_code == 200
    draft = parsed.json()
    assert draft["db_mutated"] is False
    assert draft["requires_confirmation"] is True
    assert len(draft["mixed_actions"]) == 2
    assert len(db.transactions) == 0

    # Ambiguous mixed confirmation must reject and save 0 rows
    bad = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "MIXED_TRANSACTION",
            "raw_transcript": "Gupta ji ko 500 ka maal diya aur unhone kuch diye.",
            "customer_name": "Gupta ji",
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "ambiguous_mixed_transaction"
    assert len(db.transactions) == 0

    # Atomic confirm saves BOTH ₹500 credit + ₹200 payment with shared batch_id -> net ₹300
    idem = draft["draft_id"]
    ok = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "MIXED_TRANSACTION",
            "raw_transcript": transcript,
            "customer_name": draft["extraction"]["customer_name"],
            "mixed_actions": [
                {"transaction_type": m["transaction_type"], "amount": m["amount_paise"] / 100}
                for m in draft["mixed_actions"]
            ],
            "idempotency_key": idem,
            "language": "hi",
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["status"] == "saved"
    assert len(body["saved_transaction_ids"]) == 2
    assert body["batch_id"] is not None
    assert body["balance_paise"] == 30000
    assert body["formatted_balance"] == "₹300"
    assert len(db.transactions) == 2

    # Duplicate confirm with same idempotency_key returns both saved_transaction_ids
    dup = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "MIXED_TRANSACTION",
            "raw_transcript": transcript,
            "customer_name": draft["extraction"]["customer_name"],
            "idempotency_key": idem,
            "language": "hi",
        },
    )
    assert dup.status_code == 200
    assert dup.json()["status"] == "duplicate_ignored"
    assert len(dup.json()["saved_transaction_ids"]) == 2
    assert len(db.transactions) == 2

    # Rollback test: failure on second insert rolls back customer + first insert
    db2 = InMemoryDB()
    conn2 = FakeConnection(db2)
    orig_insert_count = {"n": 0}
    orig_exec = FakeCursor.execute

    def failing_second_tx_insert(self, sql, params=None):
        if "INSERT INTO transactions" in sql:
            orig_insert_count["n"] += 1
            if orig_insert_count["n"] == 2:
                raise RuntimeError("Simulated mid-batch DB failure")
        return orig_exec(self, sql, params)

    monkeypatch.setattr(FakeCursor, "execute", failing_second_tx_insert)
    with pytest.raises(RuntimeError):
        confirm_transaction(
            conn2,
            ConfirmTransactionRequest(
                intent="MIXED_TRANSACTION",
                raw_transcript="Verma ji ko 500 ka maal diya aur unhone 200 diye.",
                customer_name="Verma ji",
                idempotency_key=uuid4(),
            ),
        )
    assert len(db2.customers) == 0
    assert len(db2.transactions) == 0
    assert len(db2.audit_logs) == 0


def test_whatsapp_reminder_missing_phone_invalid_phone_zero_balance_and_valid_url(monkeypatch):
    db = _wire_fake_db(monkeypatch)
    client = TestClient(main.app)

    # 1. Customer with ₹500 balance and missing phone
    c1 = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CREDIT_GIVEN",
            "raw_transcript": "Sharma ji ne 500 udhaar liye.",
            "customer_name": "Sharma ji",
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    ).json()
    cid = c1["customer_id"]

    rem_no_phone = client.post(f"/api/customers/{cid}/reminder", params={"language": "hi"})
    assert rem_no_phone.status_code == 200
    body1 = rem_no_phone.json()
    assert body1["phone_valid"] is False
    assert body1["whatsapp_url"] is None
    assert body1["status_reason"] is not None
    assert "₹500" in body1["message"]

    # 2. Invalid phone update rejected with 400
    bad_phone = client.patch(f"/api/customers/{cid}/phone", json={"phone": "12345"})
    assert bad_phone.status_code == 400
    assert bad_phone.json()["error"]["code"] == "invalid_phone"

    # 3. Valid phone saved -> reminder generates properly encoded wa.me URL in hi/mr/en
    ok_phone = client.patch(f"/api/customers/{cid}/phone", json={"phone": "9876543210"})
    assert ok_phone.status_code == 200
    assert ok_phone.json()["phone"] == "919876543210"

    rem_valid = client.post(f"/api/customers/{cid}/reminder", params={"language": "mr"})
    assert rem_valid.status_code == 200
    body2 = rem_valid.json()
    assert body2["phone_valid"] is True
    assert body2["has_pending_balance"] is True
    assert body2["whatsapp_url"].startswith("https://wa.me/919876543210?text=")
    assert "baki" in body2["message"].lower()

    # Voice parse also generates reminder preview without auto-sending
    v_rem = client.post(
        "/api/voice/parse",
        json={"transcript": "Sharma ji ko payment reminder bhejna hai"},
    )
    assert v_rem.status_code == 200
    assert v_rem.json()["db_mutated"] is False
    assert v_rem.json()["reminder_draft"]["whatsapp_url"].startswith("https://wa.me/919876543210?text=")

    # 4. Zero balance -> no whatsapp_url even with valid phone
    client.post(
        "/api/transactions/confirm",
        json={
            "intent": "PAYMENT_RECEIVED",
            "raw_transcript": "Sharma ji ne 500 rupaye diye.",
            "selected_customer_id": cid,
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    rem_zero = client.post(f"/api/customers/{cid}/reminder", params={"language": "en"})
    assert rem_zero.status_code == 200
    assert rem_zero.json()["has_pending_balance"] is False
    assert rem_zero.json()["whatsapp_url"] is None


def test_exact_veda_ledger_lifecycle_and_hindi_clarification_end_to_end(monkeypatch):
    db = _wire_fake_db(monkeypatch)
    client = TestClient(main.app)

    # 1. Hindi Devanagari sentence "वेद को पाँच सौ रुपए दिए" -> parse & confirm
    p_hi = client.post("/api/voice/parse", json={"transcript": "वेद को पाँच सौ रुपए दिए"}).json()
    assert p_hi["extraction"]["intent"] == "CREDIT_GIVEN"
    assert p_hi["extraction"]["customer_name"] == "वेद"
    assert p_hi["amount_paise"] == 50000
    assert len(db.transactions) == 0  # Parse never mutates

    c_hi = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CREDIT_GIVEN",
            "raw_transcript": p_hi["resolved_transcript"],
            "customer_name": p_hi["extraction"]["customer_name"],
            "amount": p_hi["extraction"]["amount"],
            "idempotency_key": p_hi["draft_id"],
            "language": "hi",
        },
    ).json()
    assert c_hi["balance_paise"] == 50000

    # 2. Section 4 exact scenario for Veda: +500 - 200 + 300 - 100 = ₹500
    step1 = client.post("/api/voice/parse", json={"transcript": "500 rupees given."}).json()
    step2 = client.post(
        "/api/voice/parse",
        json={"transcript": "Veda", "clarification_context": step1["pending_clarification"]},
    ).json()
    assert step2["requires_confirmation"] is True

    s1 = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CREDIT_GIVEN",
            "raw_transcript": step2["resolved_transcript"],
            "customer_name": step2["extraction"]["customer_name"],
            "amount": step2["extraction"]["amount"],
            "idempotency_key": step2["draft_id"],
            "language": "en",
        },
    ).json()
    veda_id = s1["customer_id"]
    assert s1["balance_paise"] == 50000

    for transcript, intent in [
        ("Veda paid 200 rupees", "PAYMENT_RECEIVED"),
        ("I gave Veda 300 rupees", "CREDIT_GIVEN"),
        ("Received 100 from Veda", "PAYMENT_RECEIVED"),
    ]:
        d = client.post("/api/voice/parse", json={"transcript": transcript}).json()
        assert d["extraction"]["intent"] == intent
        res = client.post(
            "/api/transactions/confirm",
            json={
                "intent": intent,
                "raw_transcript": transcript,
                "selected_customer_id": veda_id,
                "amount": d["extraction"]["amount"],
                "idempotency_key": d["draft_id"],
                "language": "en",
            },
        )
        assert res.status_code == 200

    hist = client.get(f"/api/customers/{veda_id}/history").json()
    assert hist["customer"]["balance_paise"] == 50000
    assert hist["customer"]["formatted_balance"] == "₹500"
    assert len(hist["transactions"]) == 4


def test_ambiguous_direction_clarification_confirm_lifecycle_preserves_customer_and_amount(monkeypatch):
    db = _wire_fake_db(monkeypatch)
    client = TestClient(main.app)

    # Turn 1: Ambiguous utterance -> asks direction, never mutates DB
    turn1 = client.post("/api/voice/parse", json={"transcript": "250 rupees to Ramesh"}).json()
    assert turn1["clarification_reason"] == "ambiguous_direction"
    assert turn1["pending_clarification"]["missing_field"] == "direction"
    assert len(db.transactions) == 0

    # Turn 2: Natural reply "Udhar diya" -> draft ready for confirmation with Ramesh + ₹250
    turn2 = client.post(
        "/api/voice/parse",
        json={"transcript": "Udhar diya", "clarification_context": turn1["pending_clarification"]},
    ).json()
    assert turn2["extraction"]["intent"] == "CREDIT_GIVEN"
    assert turn2["extraction"]["customer_name"] == "Ramesh"
    assert turn2["amount_paise"] == 25000
    assert turn2["requires_confirmation"] is True
    assert len(db.transactions) == 0

    # Confirm credit
    saved1 = client.post(
        "/api/transactions/confirm",
        json={
            "intent": turn2["extraction"]["intent"],
            "raw_transcript": turn2["resolved_transcript"],
            "customer_name": turn2["extraction"]["customer_name"],
            "amount": turn2["extraction"]["amount"],
            "idempotency_key": turn2["draft_id"],
            "language": "en",
        },
    ).json()
    assert saved1["balance_paise"] == 25000
    ramesh_id = saved1["customer_id"]

    # Second ambiguous utterance resolved as payment: "He paid me"
    turn3 = client.post("/api/voice/parse", json={"transcript": "250 rupees to Ramesh"}).json()
    turn4 = client.post(
        "/api/voice/parse",
        json={"transcript": "He paid me", "clarification_context": turn3["pending_clarification"]},
    ).json()
    assert turn4["extraction"]["intent"] == "PAYMENT_RECEIVED"
    assert turn4["amount_paise"] == 25000

    saved2 = client.post(
        "/api/transactions/confirm",
        json={
            "intent": turn4["extraction"]["intent"],
            "raw_transcript": turn4["resolved_transcript"],
            "selected_customer_id": ramesh_id,
            "amount": turn4["extraction"]["amount"],
            "idempotency_key": turn4["draft_id"],
            "language": "en",
        },
    ).json()
    assert saved2["balance_paise"] == 0


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Live PostgreSQL unavailable locally (set TEST_DATABASE_URL to run)",
)
def test_live_postgres_end_to_end_confirmation_and_history(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import database

    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    database.init_schema()
    # Verify repeated schema initialization is safe and idempotent
    database.init_schema()

    client = TestClient(main.app)
    unique_suffix = uuid4().hex[:8]
    cust_name = f"LivePG_{unique_suffix}"

    # 1. Credit + Customer creation + repeated schema init preservation
    c1 = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CREDIT_GIVEN",
            "raw_transcript": f"{cust_name} ne 500 udhaar liye.",
            "customer_name": cust_name,
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert c1.status_code == 200
    cid = c1.json()["customer_id"]
    assert c1.json()["balance_paise"] == 50000

    database.init_schema()

    # 2. Payment
    p1 = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "PAYMENT_RECEIVED",
            "raw_transcript": f"{cust_name} ne 200 rupaye diye.",
            "customer_name": cust_name,
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert p1.status_code == 200
    assert p1.json()["customer_id"] == cid
    assert p1.json()["balance_paise"] == 30000

    # 3. Concurrent idempotency race against real PostgreSQL
    race_key = str(uuid4())
    race_payload = {
        "intent": "CREDIT_GIVEN",
        "raw_transcript": f"{cust_name} ne 100 udhaar liye.",
        "selected_customer_id": cid,
        "idempotency_key": race_key,
        "language": "hi",
    }
    with ThreadPoolExecutor(max_workers=2) as pool:
        r_a, r_b = list(
            pool.map(
                lambda _: client.post("/api/transactions/confirm", json=race_payload),
                range(2),
            )
        )
    assert r_a.status_code == 200
    assert r_b.status_code == 200
    assert sorted([r_a.json()["status"], r_b.json()["status"]]) == ["duplicate_ignored", "saved"]

    # 4. Concurrent new customer creation race (pg_advisory_xact_lock prevents duplicate customer)
    race_cust = f"Concurrent_{unique_suffix}"
    with ThreadPoolExecutor(max_workers=2) as pool:
        cr_a, cr_b = list(
            pool.map(
                lambda _: client.post(
                    "/api/transactions/confirm",
                    json={
                        "intent": "CREDIT_GIVEN",
                        "raw_transcript": f"{race_cust} ne 50 udhaar liye.",
                        "customer_name": race_cust,
                        "idempotency_key": str(uuid4()),
                        "language": "hi",
                    },
                ),
                range(2),
            )
        )
    assert cr_a.status_code == 200
    assert cr_b.status_code == 200
    assert cr_a.json()["customer_id"] == cr_b.json()["customer_id"]

    # 5. Correction + Undo + Audit Logs + History
    tx_to_fix = r_a.json()["transaction_id"] or r_b.json()["transaction_id"]
    corr = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CORRECTION",
            "raw_transcript": f"{cust_name} ke 100 ko 50 kar do.",
            "selected_customer_id": cid,
            "target_transaction_id": tx_to_fix,
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert corr.status_code == 200
    assert corr.json()["balance_paise"] == 35000

    undone = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "UNDO",
            "raw_transcript": "Ruko, pichla transaction hata do.",
            "selected_customer_id": cid,
            "target_transaction_id": corr.json()["transaction_id"],
            "idempotency_key": str(uuid4()),
            "language": "hi",
        },
    )
    assert undone.status_code == 200
    assert undone.json()["balance_paise"] == 30000

    hist = client.get(f"/api/customers/{cid}/history")
    assert hist.status_code == 200
    assert hist.json()["customer"]["balance_paise"] == 30000

    # 6. Live PostgreSQL rollback verification
    with database.get_connection() as conn:
        with pytest.raises(RuntimeError):
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO customers (name, normalized_name) VALUES ('RollbackPG', 'rollbackpg');"
                    )
                raise RuntimeError("force rollback")
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS cnt FROM customers WHERE normalized_name = 'rollbackpg';")
            assert cur.fetchone()["cnt"] == 0
