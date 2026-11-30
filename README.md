<div align="center">

# Bolta Bazaar

**No typing. No menus. Just talk.**

A voice-first digital *khata* that helps India's neighbourhood shopkeepers manage customer credit (*udhaar*), record payments, and track daily accounts through natural conversations in Hindi, Marathi, and English.

[![Python 3.13.5](https://img.shields.io/badge/Python-3.13.5-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 18](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2F%20Neon-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![CI](https://github.com/Rakshit414/BoltaBazaar_WisprFlow/actions/workflows/ci.yml/badge.svg)](https://github.com/Rakshit414/BoltaBazaar_WisprFlow/actions/workflows/ci.yml)

[Live Web App (Vercel)](https://bolta-bazaar-wisprflow.vercel.app/) · [Live API Health (Render)](https://boltabazaar-wisprflow.onrender.com/api/health) · [Architecture](docs/ARCHITECTURE.md) · [API Reference](docs/API_REFERENCE.md)

</div>

---

## Live Application

| Component | Purpose | Live URL |
|---|---|---|
| **Frontend Web App (Vercel)** | Voice-first shopkeeper UI (React + TypeScript + Vite) | https://bolta-bazaar-wisprflow.vercel.app/ |
| **Backend REST API (Render)** | FastAPI validation, deterministic ledger engine & parsing API | https://boltabazaar-wisprflow.onrender.com/ |
| **API Health Check** | Live DB connectivity and parser mode verification | https://boltabazaar-wisprflow.onrender.com/api/health |

> **Note:** On the Render free tier, the first API request after inactivity may take ~30–50 seconds due to cold start. Live voice recognition works in Chrome/Edge over HTTPS; a demo fallback phrase tray is included for unsupported browsers or quick testing.

---

## Problem Statement

India's neighbourhood *kirana* stores, tea stalls, and small retailers extend credit daily, yet everyday bookkeeping still runs on paper *khatas* and memory:

- **Manual bookkeeping:** Every *udhaar* entry and payment must be written down by hand in notebooks.
- **Tracking outstanding balances:** Shopkeepers struggle to remember who owes what across dozens of regulars.
- **Time-consuming calculations:** Tallying daily pages and scratched-out totals introduces avoidable errors.
- **Hard-to-find history:** Locating past customer transactions requires flipping through weeks of paper records.
- **Typing-heavy digital apps:** Existing ledger tools require navigating multiple menus and typing every entry.
- **Language and usability barriers:** Natural shopkeeper speech mixes Hindi, Marathi, and English rather than rigid form inputs.

---

## Our Solution

Bolta Bazaar converts natural spoken Hindi, Marathi, English, and mixed-language phrases into structured, verifiable ledger actions — without forcing the shopkeeper to type or navigate complex forms.

```text
Speak → Understand → Validate → Preview → Confirm → Save
```

1. **Speak:** The shopkeeper taps a single microphone button and speaks naturally (e.g., *"Sharma ji ne 500 rupaye udhaar liye."*).
2. **Understand:** Browser `SpeechRecognition` captures the transcript, and the backend extracts intent, customer name, and amount.
3. **Validate:** Strict Pydantic schemas normalize colloquial amounts (e.g., *derh sau* -> `₹150`, *paanch sau* -> `₹500`) into integer paise and check for missing or ambiguous fields.
4. **Preview:** A large, sunlight-readable draft card displays the parsed entry and speaks a confirmation read-back aloud.
5. **Confirm:** No database write happens until the shopkeeper explicitly approves (*Sahi Hai* or saying *"Haan"*).
6. **Save:** Confirmed actions persist atomically to PostgreSQL as append-only ledger entries.

---

## Features

### Implemented Features

1. **Voice-first transaction recording:** Record credit given (`CREDIT_GIVEN`), payments received (`PAYMENT_RECEIVED`), and cash sales (`CASH_SALE`) through speech.
2. **Hindi, Marathi, and English support:** Localized UI, spoken TTS read-back (`hi-IN`, `mr-IN`, `en-IN`), and Devanagari/Latin parsing.
3. **Mixed-language transaction understanding:** Handles natural code-switched Hinglish/Marathi/English speech and colloquial Indian number words.
4. **Customer management:** Automatic normalized matching, fuzzy duplicate detection, candidate disambiguation UI, and customer phone updates.
5. **Customer transaction history:** Chronological, append-only timeline showing active, corrected, and voided entries.
6. **Outstanding balance calculation:** Real-time balances derived strictly from active PostgreSQL ledger entries (`Credit Given - Payment Received`).
7. **Daily financial summary:** Today's credit given, payments received, cash sales, transaction count, active customers, and total outstanding balance computed with `Asia/Kolkata` day boundaries.
8. **Mixed transactions:** Record multiple actions in one sentence (e.g., *"Gupta ji ko 500 ka maal diya aur unhone 200 diye"*) and commit them atomically under a shared `batch_id`.
9. **Voice-based balance queries:** Ask *"Sharma ji ka kitna baaki hai?"* or *"Aaj ka hisaab batao"* to view and hear live balances or daily totals.
10. **Transaction correction and undo:** Correct amounts or reverse entries safely via voiding (`voided_at`), replacement links (`supersedes_id`), and `audit_logs`.
11. **WhatsApp payment reminder generation:** Generate localized reminder messages and `https://wa.me/...` links for explicit manual sending.
12. **Explicit transaction confirmation & multi-turn clarification:** Ambiguous directions (e.g., *"250 rupees to Ramesh"*), missing customers, missing amounts, and duplicate names prompt clarification instead of guessing.
13. **Local deterministic parser fallback:** Works cleanly without external LLM API keys within supported Hindi, Marathi, and English patterns, plus an optional first-time `getUserMedia` / `AudioContext` microphone check.

---

## Technology Stack

| Layer | Technology | Role |
|---|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS | Mobile-first, high-contrast voice UI (`Talk`, `Customers`, `Summary`) |
| **Voice** | Browser `SpeechRecognition` & `SpeechSynthesis` | Live voice capture, spoken confirmations, OS dictation compatibility |
| **Backend** | Python 3.13.5, FastAPI, Pydantic v2, `psycopg[binary]` | Schema validation, ledger engine, normalization, REST API |
| **AI / Parsing** | Deterministic local parser + optional Gemini / Groq JSON extraction | Structure extraction only; runs locally with zero API keys required |
| **Database** | PostgreSQL 16 (Docker Compose locally; Neon in production) | Append-only financial ledger, customer records, audit trail |
| **Deployment** | Vercel (Frontend), Render (Backend), Neon (PostgreSQL) | Hosted production stack |

---

## Architecture

```mermaid
flowchart LR
    U[Shopkeeper] -->|Speaks HI/MR/EN| FE["Frontend Web App<br/>React + Vite (Vercel)"]
    FE -->|Web Speech API / OS Dictation| SR[Transcript]
    SR -->|POST /api/voice/parse| API["Backend API<br/>FastAPI (Render)"]
    API --> PARSE["Intent & Entity Extraction<br/>Local Parser / Optional Gemini or Groq"]
    PARSE --> VAL["Pydantic Validation &<br/>Integer Paise Normalization"]
    VAL -->|db_mutated = false| FE
    FE -->|Shopkeeper Reviews & Confirms| CONFIRM["POST /api/transactions/confirm"]
    CONFIRM --> CALC["Deterministic Ledger Engine<br/>(Python Integer Arithmetic)"]
    CALC -->|Atomic SQL Transaction| DB[("PostgreSQL Ledger<br/>(Neon / Local PG)")]
```

- **Frontend (Vercel):** Captures voice via Web Speech API (or fallback demo phrases), displays the draft card, handles voice/tap confirmation, and renders customer history and daily summaries.
- **Backend API (Render):** Keeps parsing (`POST /api/voice/parse`) strictly read-only, normalizes Indian numerals and currency deterministically, enforces ledger invariants, and handles all database writes (`POST /api/transactions/confirm`).
- **Database (Neon PostgreSQL):** Stores `customers`, append-only `transactions`, `audit_logs`, and `settings` with `BIGINT` paise amounts and unique idempotency/supersession indexes.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/API_REFERENCE.md](docs/API_REFERENCE.md) for full details.

---

## Financial Correctness and Safety

- **Money stored in integer paise:** Every transaction amount is stored as `BIGINT` paise (`₹500 = 50000`, `amount_paise > 0`), eliminating floating-point rounding drift.
- **AI never calculates balances:** Optional LLM extraction returns intent, customer, and numeric amounts only; all balances and daily totals are calculated deterministically in Python/SQL.
- **Confirmation before persistence:** `POST /api/voice/parse` always returns `db_mutated: false`; no ledger row is written until `POST /api/transactions/confirm` is called after explicit confirmation.
- **Idempotency protection:** Every draft generates a UUID `idempotency_key` backed by a unique partial index on `audit_logs.idempotency_key` to prevent duplicate saves on retries or double taps.
- **Append-only ledger & audit trail:** Corrections and undos set `voided_at` on the target row, link any replacement via `supersedes_id` (enforced unique), and write an `audit_logs` record instead of deleting financial history.
- **Atomic mixed transactions:** Multi-action sentences save all rows under one PostgreSQL transaction and `batch_id`, or roll back completely on error.
- **Manual-only WhatsApp reminders:** The backend generates a preview message and `wa.me` link; WhatsApp never opens or sends automatically without shopkeeper action.

---

## Installation and Local Development

### Prerequisites

- **Python 3.13.5** (exact version targeted in `backend/.python-version` and `render.yaml`)
- **Node.js 22+** and `npm`
- **PostgreSQL 16** (optional locally; Docker Compose includes PostgreSQL 16 automatically)
- **Docker & Docker Compose** (for containerized local startup)

### 1. Clone the repository

```bash
git clone https://github.com/Rakshit414/BoltaBazaar_WisprFlow.git
cd BoltaBazaar_WisprFlow
```

### 2. Environment configuration (Optional for Docker/read-only demo)

Copy `.env.example` to `.env` if running without Docker or configuring Neon/LLM keys:

```bash
cp .env.example .env
```

All variables in `.env.example` are placeholders; the application starts even without `.env` or LLM API keys (using the local deterministic parser fallback).

### 3. Option A — Run with Docker Compose

```bash
docker compose up --build
```

- Frontend UI: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- Health Check: `http://localhost:8000/api/health`

### 4. Option B — Local Backend + Frontend Setup

**Backend (PowerShell / Windows):**

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
# Optional: connect local PostgreSQL or Neon
$env:DATABASE_URL="postgresql://postgres:postgres@localhost:5432/bolta_bazaar"
backend\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --reload --port 8000
```

**Frontend:**

```powershell
npm.cmd --prefix frontend install
npm.cmd --prefix frontend run dev
```

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for full setup notes and conventions.

---

## Deployment

Bolta Bazaar deploys cleanly across **Neon** (PostgreSQL), **Render** (FastAPI backend), and **Vercel** (Vite React frontend):

1. **Neon PostgreSQL:** Provision a PostgreSQL 16 database and copy `DATABASE_URL` (`sslmode=require` is automatically applied for `.neon.tech` hosts in `backend/database.py`). Schema from `backend/migrations/init.sql` applies idempotently on startup/first DB query.
2. **Render Backend:** Deploy from `render.yaml` (`rootDir: backend`, build `pip install -r requirements.txt`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`, health check `/api/health`). Configure `DATABASE_URL`, `FRONTEND_URL`, and optional `LLM_PROVIDER`, `LLM_MODEL`, `GEMINI_API_KEY` / `GROQ_API_KEY`.
3. **Vercel Frontend:** Deploy with Root Directory `frontend` (Vite preset, SPA rewrite in `frontend/vercel.json`) and `VITE_API_URL` pointing to your Render backend URL. Ensure Render `FRONTEND_URL` matches the exact Vercel HTTPS origin without a trailing slash.

Full instructions and troubleshooting are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

---

## Testing

```powershell
# Backend unit & API tests (uses in-memory FakeConnection DB harness)
backend\.venv\Scripts\python.exe -m pytest tests -v

# Optional: include live PostgreSQL integration test when PostgreSQL is reachable
$env:TEST_DATABASE_URL="postgresql://postgres:postgres@localhost:5432/bolta_bazaar"
backend\.venv\Scripts\python.exe -m pytest tests -v

# Frontend TypeScript check and production Vite build
npm.cmd --prefix frontend run build
```

- **Verified local backend run:** `36 passed, 1 skipped` (`test_live_postgres_end_to_end_confirmation_and_history` is skipped locally when `TEST_DATABASE_URL` is unset).
- **Verified frontend build:** `tsc -b && vite build` succeeds cleanly.
- See [docs/TESTING.md](docs/TESTING.md) for coverage details and mocked vs. live PostgreSQL test boundaries.

---

## Roadmap

Capabilities clearly **planned for future releases** (not yet implemented):

- Expanded support for additional regional Indian languages and rural dialects.
- Enhanced acoustic noise suppression for busy market environments.
- Offline-first transaction capture queue with background sync.
- Customer payment links and UPI settlement integrations.
- Inventory tracking, item-level billing, and small-retailer business analytics.

---

## Project Structure

```text
BoltaBazaar_WisprFlow/
├── .github/
│   ├── ISSUE_TEMPLATE/
│   │   ├── bug_report.md
│   │   └── feature_request.md
│   ├── workflows/
│   │   └── ci.yml
│   └── pull_request_template.md
├── backend/
│   ├── migrations/
│   │   └── init.sql
│   ├── .python-version
│   ├── customers.py
│   ├── database.py
│   ├── ledger.py
│   ├── main.py
│   ├── models.py
│   ├── requirements.txt
│   ├── schemas.py
│   ├── utils.py
│   └── voice.py
├── docs/
│   ├── API_REFERENCE.md
│   ├── ARCHITECTURE.md
│   ├── DATABASE.md
│   ├── DEPLOYMENT.md
│   ├── DEVELOPMENT.md
│   ├── SECURITY.md
│   ├── TESTING.md
│   └── USER_GUIDE.md
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── App.tsx
│   │   ├── i18n.ts
│   │   ├── index.css
│   │   └── main.tsx
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── tailwind.config.js
│   ├── tsconfig.json
│   ├── vercel.json
│   └── vite.config.ts
├── tests/
│   ├── test_ledger.py
│   ├── test_utils.py
│   └── test_voice.py
├── .env.example
├── .gitignore
├── docker-compose.yml
├── Dockerfile
├── LICENSE
├── README.md
└── render.yaml
```

---

## Contributing and License

Contributions are welcome! Please read [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) before opening an issue or pull request, and use the provided `.github/` templates.

Licensed under the [MIT License](LICENSE).
