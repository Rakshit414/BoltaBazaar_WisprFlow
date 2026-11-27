# Bolta Bazaar

Voice-first digital munshi (khata/udhaar assistant) for small Indian shopkeepers.

> "No typing, no menus, no training. If you can talk, you can keep a khata."

## Status: Day 1 Foundation

Current scope implemented:
- Simplified React + TypeScript + Tailwind + Vite frontend shell (`Talk`, `Customers`, `Summary`)
- FastAPI backend with strict Pydantic schema validation, integer-paise colloquial amount normalization, and customer name normalization
- PostgreSQL append-only schema (`backend/migrations/init.sql`)
- Docker & Docker Compose configuration (starts without `.env` or LLM API keys)
- Unit & API foundation tests (`pytest`)

## Quick Start with Docker Compose

Requires no `.env` file or API keys to boot with the deterministic local fallback:

```bash
docker compose up --build
```

- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- Health Check: `http://localhost:8000/api/health`

## Local Development (Without Docker)

### 1. Backend (Python 3.13.5)

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --reload --port 8000
```

### 2. Frontend

```powershell
npm.cmd --prefix frontend install
npm.cmd --prefix frontend run dev
```

### 3. Tests

```powershell
backend\.venv\Scripts\python.exe -m pytest tests\
npm.cmd --prefix frontend run build
```

## Environment Variables

Copy `.env.example` to `.env` only when connecting an external Neon PostgreSQL database or Gemini/Groq API keys. See `.env.example` for all supported variables.
