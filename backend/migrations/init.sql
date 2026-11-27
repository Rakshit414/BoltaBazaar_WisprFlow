-- Bolta Bazaar initial PostgreSQL schema
-- Enforces integer paise (BIGINT), UUID PKs, TIMESTAMPTZ, and append-only ledger rules.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS customers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    aliases TEXT[] NOT NULL DEFAULT '{}',
    phone TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_customers_normalized_name
    ON customers (normalized_name);

CREATE INDEX IF NOT EXISTS idx_customers_aliases_gin
    ON customers USING GIN (aliases);

CREATE TABLE IF NOT EXISTS transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID REFERENCES customers(id),
    type TEXT NOT NULL CHECK (type IN ('CREDIT_GIVEN', 'PAYMENT_RECEIVED', 'CASH_SALE')),
    amount_paise BIGINT NOT NULL CHECK (amount_paise > 0),
    raw_transcript TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    voided_at TIMESTAMPTZ,
    supersedes_id UUID REFERENCES transactions(id),
    batch_id UUID,
    CONSTRAINT chk_transactions_no_self_supersede CHECK (supersedes_id IS DISTINCT FROM id),
    CONSTRAINT chk_transactions_customer_required_for_udhaar CHECK (
        type = 'CASH_SALE' OR customer_id IS NOT NULL
    )
);

CREATE INDEX IF NOT EXISTS idx_transactions_customer_active
    ON transactions (customer_id, created_at DESC)
    WHERE voided_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_transactions_created_at
    ON transactions (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_transactions_batch_id
    ON transactions (batch_id)
    WHERE batch_id IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS idx_transactions_single_replacement
    ON transactions (supersedes_id)
    WHERE supersedes_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    action TEXT NOT NULL CHECK (action IN ('CREATE', 'CORRECT', 'UNDO', 'CREATE_CUSTOMER')),
    target_transaction_id UUID REFERENCES transactions(id),
    replacement_transaction_id UUID REFERENCES transactions(id),
    raw_transcript TEXT,
    idempotency_key UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE audit_logs
    ADD COLUMN IF NOT EXISTS idempotency_key UUID;

CREATE UNIQUE INDEX IF NOT EXISTS idx_audit_logs_idempotency_key
    ON audit_logs (idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at
    ON audit_logs (created_at DESC);

CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    language TEXT NOT NULL DEFAULT 'hi' CHECK (language IN ('hi', 'mr', 'en')),
    onboarding_completed BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO settings (id, language, onboarding_completed)
VALUES (1, 'hi', FALSE)
ON CONFLICT (id) DO NOTHING;
