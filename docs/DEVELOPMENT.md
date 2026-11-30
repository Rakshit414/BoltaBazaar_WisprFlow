# Development Guide

## Local Development Setup

### Option 1: Docker Compose (Full Stack + PostgreSQL 16)

```bash
docker compose up --build
```

Services started:
- PostgreSQL 16 (`localhost:5432`, auto-runs `backend/migrations/init.sql`)
- FastAPI Backend (`http://localhost:8000`)
- Vite Frontend (`http://localhost:5173`)

### Option 2: Native Local Environment (Python 3.13.5 + Node.js 22+)

1. **Create virtual environment and install backend dependencies:**
   ```powershell
   python -m venv backend\.venv
   backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
   ```
2. **Start FastAPI backend:**
   ```powershell
   # Optional: set DATABASE_URL if running PostgreSQL locally or using Neon
   $env:DATABASE_URL="postgresql://postgres:postgres@localhost:5432/bolta_bazaar"
   backend\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --reload --port 8000
   ```
3. **Install and start Vite frontend:**
   ```powershell
   npm.cmd --prefix frontend install
   npm.cmd --prefix frontend run dev
   ```
   > On Windows systems where PowerShell script execution blocks `npm.ps1`, run `npm.cmd`.

## Folder Responsibilities

- `backend/main.py` — FastAPI routes, CORS, lifespan initialization, localized error formatting.
- `backend/schemas.py` — Strict Pydantic v2 models (`extra="forbid"`).
- `backend/voice.py` — Local deterministic Hinglish/Hindi/Marathi/English parser, optional Gemini/Groq JSON extractor, clarification classifier, and read-back generators.
- `backend/utils.py` — Integer paise conversion, colloquial number normalization, honorific stripping, Indian currency formatting, and phone validation.
- `backend/ledger.py` — Balance/summary arithmetic and atomic PostgreSQL transaction/correction/undo logic.
- `backend/customers.py` — Normalized + fuzzy customer lookup and balance aggregation SQL.
- `backend/database.py` — `psycopg` connection helper with Neon SSL enforcement and lazy schema initialization.
- `frontend/src/pages/` — `Talk.tsx`, `Customers.tsx`, `Summary.tsx`.
- `frontend/src/components/` — `DraftCard.tsx`, `MicButton.tsx`, `MicCalibration.tsx`, `BottomNav.tsx`, `ErrorMessage.tsx`.
- `frontend/src/services/` — `api.ts` (typed REST client), `voice.ts` (Web Speech API wrappers).
- `frontend/src/i18n.ts` — Complete `hi` / `mr` / `en` UI localization dictionary.
- `tests/` — Pytest suite (`test_utils.py`, `test_voice.py`, `test_ledger.py`).

## Coding & Ledger Conventions

- Keep financial calculations strictly in **integer paise** (`int` / PostgreSQL `BIGINT`).
- Preserve the **read-only parse / confirmation-before-save** boundary (`POST /api/voice/parse` must never mutate DB).
- Never delete or overwrite ledger rows; use `voided_at`, `supersedes_id`, and `audit_logs`.
- Keep all user-facing strings localized across `hi`, `mr`, and `en` in `frontend/src/i18n.ts`.
- Never commit `.env` files, API keys, screenshots, or presentation exports (`pitch_deck/`, `*.pdf`, `*.pptx`).

## Pre-Commit Verification Checklist

```powershell
# 1. Run all backend tests
backend\.venv\Scripts\python.exe -m pytest tests -v

# 2. Run TypeScript check and production Vite build
npm.cmd --prefix frontend run build

# 3. Verify staged files contain no secrets, .env, screenshots, or pitch decks
git status -s
```
