# Bolta Bazaar

Voice-first digital munshi (khata / credit-ledger assistant) for small Indian shopkeepers.

> "No typing, no menus, no training. If you can talk, you can keep a khata."

## Implemented Features

- **Voice Input & Spoken Read-Back:** Primary browser `SpeechRecognition` (`hi-IN`, `mr-IN`, `en-IN`), `SpeechSynthesis` read-back, spoken `"Haan"` / `"Nahi"` confirmation, plus a clearly labelled demo fallback phrase tray.
- **Read-Only Parsing & Explicit Confirmation:** `POST /api/voice/parse` never writes to the database. All entries (`CREDIT_GIVEN`, `PAYMENT_RECEIVED`, `CASH_SALE`, `MIXED_TRANSACTION`, `CORRECTION`, `UNDO`) show a large draft card and require explicit confirmation (`Sahi Hai` or `"Haan"`).
- **Atomic Mixed Transactions:** Supports compound sentences such as `"Gupta ji ko 500 ka maal diya aur unhone 200 diye"`, previewing both actions together and saving them atomically with a shared `batch_id`.
- **Integer-Paise Append-Only Ledger:** All amounts are stored as PostgreSQL `BIGINT` paise and calculated in Python (`Balance = Total CREDIT_GIVEN - Total PAYMENT_RECEIVED`, excluding voided entries and `CASH_SALE`).
- **Correction & Undo Safety:** Corrections and undos lock the target entry, void it (`voided_at`), link replacements via `supersedes_id` (enforced unique in PostgreSQL), and record `audit_logs` atomically.
- **Duplicate Protection & Concurrency:** Drafts carry an `idempotency_key` (`audit_logs` unique index + savepoint handling) and customer creation uses PostgreSQL advisory locks (`pg_advisory_xact_lock`).
- **Ambiguity Handling:** Duplicate customer surnames (e.g., `Ramesh Sharma` vs `Suresh Sharma`) and ambiguous correction/undo targets prompt interactive selection instead of guessing.
- **Daily Summary Screen:** Real integer-paise daily totals (`Asia/Kolkata` boundaries) for credit given today, payments received today, transactions today, active customers, total outstanding balance, and spoken summary (`"Aaj ka hisaab batao"`).
- **Customers, History & WhatsApp Reminders:** Real PostgreSQL customer balances, text/voice search, timestamped append-only history, inline phone validation, and localized manual click-to-chat WhatsApp payment reminders (`https://wa.me/...`).
- **Multilingual UI:** Hindi, Marathi, and English labels, spoken responses, and localized error messages.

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

## Cloud Deployment (Neon + Render + Vercel)

No secrets or service URLs are committed in this repository; configure them in each hosting dashboard:

1. **Database (Neon):**
   - Create a PostgreSQL 16 project in Neon and copy the `DATABASE_URL` (`sslmode=require`).
   - Optionally paste `backend/migrations/init.sql` in the Neon SQL Editor (the backend also applies `init.sql` idempotently on startup/first DB request).
2. **Backend (Render):**
   - Connect `Rakshit414/Bolta-Bazaar_WisprFlow` (`main` branch) or use `render.yaml`.
   - **Root Directory:** `backend` | **Python:** `3.13.5` (`backend/.python-version`)
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/api/health`
   - **Environment Variables:** `DATABASE_URL`, `FRONTEND_URL` (your Vercel URL), plus optional `LLM_PROVIDER`, `LLM_MODEL`, `GEMINI_API_KEY` / `GROQ_API_KEY`.
3. **Frontend (Vercel):**
   - Import the repo with **Root Directory:** `frontend` (Framework: `Vite`, Build: `npm run build`, Output: `dist`; SPA refresh rewrites configured in `frontend/vercel.json`).
   - **Environment Variable:** `VITE_API_URL` set to your Render backend URL.
   - Update `FRONTEND_URL` on Render to match your exact Vercel HTTPS origin (`https://<your-app>.vercel.app`, without trailing slash).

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
- `POST /api/voice/parse` — Read-only speech transcript parsing, summary/reminder previews & disambiguation
- `POST /api/transactions/confirm` — Atomic ledger persistence (single, mixed, correction, and undo)
- `GET /api/customers?q=` — Customer list with computed outstanding balances
- `GET /api/customers/{id}/history` — Append-only transaction timeline for a customer
- `PATCH /api/customers/{id}/phone` — Validate and store customer phone number
- `POST /api/customers/{id}/reminder` — Generate localized WhatsApp reminder draft & `wa.me` link
- `GET /api/transactions/last` — Most recent active transaction preview
- `GET /api/summary/daily` — Daily ledger totals in integer paise (`Asia/Kolkata`)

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

- **Docker & Live PostgreSQL Verification Pending:** Docker Desktop is not installed in the current build machine; live container startup (`docker compose up --build`) and live PostgreSQL integration tests remain pending until Docker Desktop or a Neon `DATABASE_URL` is connected.
- **Browser Speech API Support:** Live browser speech recognition depends on browser support (`Chrome` / `Edge` on desktop/Android over HTTPS); unsupported browsers use the clearly labelled demo fallback tray.
- **Wispr Flow:** Supported at the OS dictation level where installed; no undocumented Wispr Flow API integration is claimed.
