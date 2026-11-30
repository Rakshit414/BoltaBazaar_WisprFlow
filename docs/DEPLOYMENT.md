# Deployment Guide

Bolta Bazaar is configured for cloud deployment using **Neon** (PostgreSQL), **Render** (FastAPI backend), and **Vercel** (React + Vite frontend), as well as local containerized execution via **Docker Compose**.

## 1. Database Setup (Neon PostgreSQL)

1. Create a PostgreSQL 16 project in [Neon](https://neon.tech/).
2. Copy the connection string (`DATABASE_URL`).
3. **SSL Handling:** `backend/database.py` automatically injects `sslmode=require` for `.neon.tech` hosts when `sslmode=` is absent from `DATABASE_URL`.
4. **Schema Setup:** No manual migration step is required; `init.sql` runs idempotently on FastAPI startup and on first DB request (`ensure_schema_initialized()`). You can optionally run `backend/migrations/init.sql` directly in the Neon SQL Editor.

## 2. Backend Setup (Render)

The repository includes [render.yaml](../render.yaml):

- **Runtime:** Python `3.13.5` (pinned via `backend/.python-version` and `PYTHON_VERSION` in `render.yaml`)
- **Root Directory:** `backend`
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path:** `/api/health`

### Required & Optional Backend Environment Variables

| Variable | Required | Value / Notes |
|---|---|---|
| `DATABASE_URL` | Yes | Neon PostgreSQL connection string |
| `FRONTEND_URL` | Yes | Exact Vercel origin (e.g., `https://bolta-bazaar-wisprflow.vercel.app`, no trailing slash). Supports comma-separated multiple origins. |
| `PYTHON_VERSION` | Recommended | `3.13.5` |
| `LLM_PROVIDER` | Optional | `gemini` (default) or `groq` |
| `LLM_MODEL` | Optional | `gemini-2.5-flash` (default) |
| `GEMINI_API_KEY` | Optional | Leave blank to run in deterministic `local_fallback` mode |
| `GROQ_API_KEY` | Optional | Alternative LLM provider key |

## 3. Frontend Setup (Vercel)

1. Import `Rakshit414/BoltaBazaar_WisprFlow` into Vercel.
2. Set **Root Directory** to `frontend`.
3. **Framework Preset:** `Vite` (`npm run build`, output directory `dist`).
4. **SPA Routing:** [frontend/vercel.json](../frontend/vercel.json) rewrites all routes (`/(.*)`) to `/index.html` so direct loads or browser refreshes do not return 404.
5. Configure **Environment Variable** `VITE_API_URL` to your Render HTTPS base URL (e.g., `https://boltabazaar-wisprflow.onrender.com`, without trailing slash).
6. Redeploy the frontend after updating `VITE_API_URL` (Vite injects `VITE_*` variables at build time).

## 4. Docker Compose (Containerized Local Deployment)

```bash
docker compose up --build
```

[docker-compose.yml](../docker-compose.yml) starts:
- `db` (`postgres:16-alpine` on port `5432`, auto-initialized with `backend/migrations/init.sql`)
- `backend` (`Dockerfile` target `backend` on port `8000`)
- `frontend` (`Dockerfile` target `frontend` preview server on port `5173`)

## Troubleshooting

- **CORS Errors (`Access-Control-Allow-Origin`):** Confirm `FRONTEND_URL` on Render matches the exact browser origin (`https://...`) without a trailing `/`.
- **Initial Slow Response on Render Free Tier:** Free-tier Render web services spin down after inactivity; wait ~30–50s on `/api/health` for cold start.
- **Browser Mic Blocked:** Chrome/Edge require HTTPS (production Vercel) or `localhost` to access `navigator.mediaDevices.getUserMedia` and `SpeechRecognition`.
