# Database Design

Bolta Bazaar uses PostgreSQL 16 (via `psycopg[binary]` with `dict_row`) to maintain an append-only, auditable ledger.

## Schema Overview

The authoritative DDL lives in [backend/migrations/init.sql](../backend/migrations/init.sql). It requires `pgcrypto` for `gen_random_uuid()`.

```mermaid
erDiagram
    customers ||--o{ transactions : "customer_id (nullable for CASH_SALE)"
    transactions ||--o| transactions : "supersedes_id (unique replacement)"
    transactions ||--o{ audit_logs : "target / replacement"

    customers {
        UUID id PK
        TEXT name
        TEXT normalized_name
        TEXT_ARRAY aliases
        TEXT phone
        TIMESTAMPTZ created_at
    }

    transactions {
        UUID id PK
        UUID customer_id FK
        TEXT type "CREDIT_GIVEN | PAYMENT_RECEIVED | CASH_SALE"
        BIGINT amount_paise "> 0"
        TEXT raw_transcript
        TIMESTAMPTZ created_at
        TIMESTAMPTZ voided_at
        UUID supersedes_id FK
        UUID batch_id
    }

    audit_logs {
        UUID id PK
        TEXT action "CREATE | CORRECT | UNDO | CREATE_CUSTOMER"
        UUID target_transaction_id FK
        UUID replacement_transaction_id FK
        TEXT raw_transcript
        UUID idempotency_key "Unique partial index"
        TIMESTAMPTZ created_at
    }

    settings {
        INTEGER id PK "CHECK (id = 1)"
        TEXT language "hi | mr | en"
        BOOLEAN onboarding_completed
        TIMESTAMPTZ updated_at
    }
```

## Ledger Rules & Constraints

1. **Integer Paise (`BIGINT`):** `transactions.amount_paise` stores all currency amounts in paise with `CHECK (amount_paise > 0)`. Zero, negative, or floating-point column types are never used.
2. **Customer Association Guard:** `chk_transactions_customer_required_for_udhaar` requires `customer_id IS NOT NULL` whenever `type` is `CREDIT_GIVEN` or `PAYMENT_RECEIVED` (only `CASH_SALE` may omit `customer_id`).
3. **Computed Balances:** Customer balances are never stored as mutable balance columns. Instead, balances are computed from active rows (`voided_at IS NULL`):
   $$\text{Balance (paise)} = \sum \text{CREDIT\_GIVEN} - \sum \text{PAYMENT\_RECEIVED}$$
   `CASH_SALE` transactions appear in daily summaries but do not modify customer *udhaar*.
4. **Append-Only Corrections & Undo:**
   - Entries are never deleted or overwritten in place.
   - An `UNDO` sets `voided_at = NOW()` on the locked row and inserts an `audit_logs` record (`action = 'UNDO'`).
   - A `CORRECTION` sets `voided_at = NOW()` on the target row, inserts a new active replacement row with `supersedes_id = target_id` preserving original customer and transaction type, and records `audit_logs` (`action = 'CORRECT'`).
   - Partial unique index `idx_transactions_single_replacement` ensures a transaction can be superseded at most once (`chk_transactions_no_self_supersede` forbids self-links).
5. **Atomic Mixed Transactions:** When a sentence logs both credit and payment (e.g., goods given on credit + partial cash paid), both rows share a generated `batch_id` UUID and execute inside a single `with conn.transaction():` block.
6. **Idempotency & Concurrency:**
   - Partial unique index `idx_audit_logs_idempotency_key` (`WHERE idempotency_key IS NOT NULL`) prevents duplicate transaction persistence on double-taps or network retries; unique violations recover gracefully via `SAVEPOINT` and return `status: "duplicate_ignored"`.
   - Customer creation acquires `pg_advisory_xact_lock(hashtext(normalized_name))` so concurrent requests for the same new customer name cannot create duplicate customer rows.

## Migrations & Initialization

- **Docker Compose:** Mounts `backend/migrations/init.sql` into `/docker-entrypoint-initdb.d/01_init.sql`.
- **Application Runtime:** `backend/database.py` calls `init_schema()` during FastAPI lifespan startup and uses `ensure_schema_initialized()` lazily if PostgreSQL (e.g., Neon cold start) becomes reachable on a later request. All statements use `CREATE ... IF NOT EXISTS` and `ON CONFLICT DO NOTHING` for idempotent execution.
