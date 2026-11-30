# Security & Financial Integrity

## 1. Secret & Credential Hygiene

- Real credentials (`DATABASE_URL`, `GEMINI_API_KEY`, `GROQ_API_KEY`) must only reside in `.env` (locally) or hosting dashboards (Render / Vercel).
- `.env` and `.env.*` (except `.env.example` placeholders) are excluded in `.gitignore` and verified via CI checks (`.github/workflows/ci.yml`).
- Frontend Vite builds only receive `VITE_API_URL`; LLM keys and database connection strings are never passed to or bundled into `frontend/dist/`.
- SSL (`sslmode=require`) is automatically enforced in `backend/database.py` for `.neon.tech` PostgreSQL connections.

## 2. API Input Validation & Read-Only Safety

- **Zero Extra Fields:** All request/response schemas in `backend/schemas.py` set `ConfigDict(extra="forbid")`.
- **Client Cannot Dictate Balances:** `ConfirmTransactionRequest` forbids client-computed balances or pre-scaled `amount_paise` — the backend converts `amount` using `Decimal` (`rupees_to_paise`) and computes balances strictly from stored ledger rows.
- **Read-Only Parse Separation:** `POST /api/voice/parse` never writes to `customers`, `transactions`, or `audit_logs` (`db_mutated: false`).

## 3. Financial Data & Audit Integrity

- **Positive Integer Amounts Only:** `transactions.amount_paise` is `BIGINT CHECK (amount_paise > 0)` and Pydantic enforces `gt=0` with finite float checks (`math.isnan`/`math.isinf` rejected).
- **Append-Only Ledger:** Rows are never deleted or overwritten. Corrections and undo operations mark target rows with `voided_at`, enforce single-replacement constraints (`idx_transactions_single_replacement`), prevent double-voiding (`already_voided`), and log `CREATE`, `CORRECT`, `UNDO`, and `CREATE_CUSTOMER` events in `audit_logs`.
- **Idempotency & Concurrency:** Duplicate confirm retries hit `idx_audit_logs_idempotency_key` cleanly without double-charging balances; concurrent new customer creations serialize via `pg_advisory_xact_lock`.
- **CORS Allow-List:** FastAPI `CORSMiddleware` restricts origins to configured `FRONTEND_URL` origins plus local Vite ports (`5173`).
- **Manual Messaging Safety:** WhatsApp reminder endpoints only assemble `https://wa.me/...` drafts after phone normalization; no external message is dispatched automatically.

## Security Audit Status

- Full Git history scan (`git log -p --all`) confirmed zero committed Neon URLs, Gemini keys (`AIza...`), or Groq keys (`gsk_...`).
- Production JS bundle checks confirmed zero embedded backend keys or `localhost:8000` leaks when `VITE_API_URL` is configured for production.
