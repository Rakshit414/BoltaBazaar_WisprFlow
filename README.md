# Bolta Bazaar

Voice-first digital munshi (khata / credit-ledger assistant) for small Indian shopkeepers.

> "No typing, no menus, no training. If you can talk, you can keep a khata."

## Implemented Features (Day 2 + Reliability Pass)

- **Voice Input & Spoken Read-Back:** Primary browser `SpeechRecognition` (`hi-IN`, `mr-IN`, `en-IN`), `SpeechSynthesis` read-back, spoken `"Haan"` / `"Nahi"` confirmation, plus a clearly labelled demo fallback phrase tray.
- **Read-Only Parsing & Explicit Confirmation:** `POST /api/voice/parse` never writes to the database. All entries (`CREDIT_GIVEN`, `PAYMENT_RECEIVED`, `CASH_SALE`, `CORRECTION`, `UNDO`) show a large draft card and require explicit confirmation (`Sahi Hai` or `"Haan"`).
- **Integer-Paise Append-Only Ledger:** All amounts are stored as PostgreSQL `BIGINT` paise and calculated in Python (`Balance = Total CREDIT_GIVEN - Total PAYMENT_RECEIVED`, excluding voided entries and `CASH_SALE`).
- **Correction & Undo Safety:** Corrections and undos lock the target entry, void it (`voided_at`), link replacements via `supersedes_id` (enforced unique in PostgreSQL), and record `audit_logs` atomically.
- **Duplicate Protection & Concurrency:** Drafts carry an `idempotency_key` (`audit_logs` unique index + savepoint handling) and customer creation uses PostgreSQL advisory locks (`pg_advisory_xact_lock`).
- **Ambiguity Handling:** Duplicate customer surnames (e.g., `Ramesh Sharma` vs `Suresh Sharma`) and ambiguous correction/undo targets prompt interactive selection instead of guessing.
- **Customers & History Screen:** Real PostgreSQL customer balances, text/voice search, and timestamped append-only transaction history (`Active` / `Corrected` / `Voided` badges + original transcript).
- **Multilingual UI:** Hindi, Marathi, and English labels and localized error messages (`Summary` screen currently shows a `Coming Soon` placeholder shell).

## Technology Stack

- **Frontend:** React 18, TypeScript, Tailwind CSS, Vite
- **Backend:** Python 3.13.5, FastAPI, Pydantic v2, `psycopg[binary]`
- **Database:** PostgreSQL 16 (local via Docker Compose; Neon optional for hosted deployment)
- **Voice:** Browser Web Speech API (`SpeechRecognition` & `SpeechSynthesis`)
- **AI / Fallback:** Optional Gemini Flash or Groq JSON mode with deterministic local parser fallback (works without API keys)

## Docker Setup (Recommended)

Starts PostgreSQL (`db`), FastAPI (`backend`), and Vite frontend (`frontend`) with **no `.env` file or API keys required**:

```bash
docker compose up --build
```

- Frontend UI: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- Health Check: `http://localhost:8000/api/health`

## Local Setup (Without Docker)

### 1. Backend (Python 3.13.5)

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
# Optional: point DATABASE_URL to your local PostgreSQL or Neon database
$env:DATABASE_URL="postgresql://postgres:postgres@localhost:5432/bolta_bazaar"
backend\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --reload --port 8000
```

### 2. Frontend

```powershell
npm.cmd --prefix frontend install
npm.cmd --prefix frontend run dev
```

## Environment Variables

See `.env.example`:

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `DATABASE_URL` | For persistence | Local Docker PG in Compose | PostgreSQL / Neon connection string |
| `LLM_PROVIDER` | Optional | `gemini` | `gemini` or `groq` |
| `LLM_MODEL` | Optional | `gemini-2.5-flash` | Model identifier |
| `GEMINI_API_KEY` | Optional | Empty | Enables Gemini Flash JSON extraction |
| `GROQ_API_KEY` | Optional | Empty | Enables Groq JSON extraction |
| `FRONTEND_URL` | Optional | `http://localhost:5173` | Allowed CORS origin |
| `VITE_API_URL` | Optional | `http://localhost:8000` | Backend API base URL for Vite build |

## API Endpoints

- `GET /api/health` — Server, database connectivity, and active parser mode
- `GET /api/settings` / `PATCH /api/settings` — Language & onboarding settings
- `POST /api/voice/parse` — Read-only speech transcript parsing & disambiguation preview
- `POST /api/transactions/confirm` — Atomic ledger persistence, correction, and undo
- `GET /api/customers?q=` — Customer list with computed outstanding balances
- `GET /api/customers/{id}/history` — Append-only transaction timeline for a customer
- `GET /api/transactions/last` — Most recent active transaction preview

## Test Commands

```powershell
# Backend unit & API test suite (in-memory DB harness runs without PG)
backend\.venv\Scripts\python.exe -m pytest tests -v

# Optional: include live PostgreSQL integration tests when DB is running
$env:TEST_DATABASE_URL="postgresql://postgres:postgres@localhost:5432/bolta_bazaar"
backend\.venv\Scripts\python.exe -m pytest tests -v

# Frontend TypeScript check & production build
npm.cmd --prefix frontend run build
```

## Current Limitations

- **Summary Screen:** Currently a `Coming Soon` placeholder shell (daily briefing & stock features are scheduled for Day 3–4).
- **Compound Multi-Transaction Sentences:** In local fallback mode, compound sentences containing multiple transactions (e.g., credit + payment in one utterance) ask for clarification one transaction at a time instead of splitting automatically.
- **Browser Speech API Support:** Live browser speech recognition depends on browser support (`Chrome` / `Edge` on desktop/Android); unsupported browsers use the clearly labelled demo fallback tray.
- **Wispr Flow:** Supported at the OS dictation level where installed; no undocumented Wispr Flow API integration is claimed.
