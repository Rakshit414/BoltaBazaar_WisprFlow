# Testing Guide

## Backend Test Suite

Run all unit and FastAPI integration tests using the local Python 3.13.5 environment:

```powershell
backend\.venv\Scripts\python.exe -m pytest tests -v
```

### Coverage Breakdown

| Test File | Scope | Database Mode |
|---|---|---|
| `tests/test_utils.py` | Devanagari & Latin numerals, colloquial Indian phrases (*derh sau*, *sava*, *dhai*), negative/verb rejection, Indian comma formatting, customer honorific stripping, WhatsApp phone validation | Pure unit tests |
| `tests/test_voice.py` | Strict Pydantic schema validation (`extra="forbid"`), multilingual local fallback parsing (`hi`/`mr`/`en`), mixed transactions, multi-turn customer/amount/direction clarifications, 5 clarification categories, read-only `db_mutated=False` checks | `TestClient` (no DB required) |
| `tests/test_ledger.py` | Integer-paise balance & daily IST summary math, fuzzy duplicate surname disambiguation, idempotency protection & concurrency recovery, append-only corrections/undo & double-void rejection, atomic mixed saves, WhatsApp reminder drafts, live PG test | In-memory `FakeConnection` harness (36 tests) + 1 skipped live PG test |

### Live PostgreSQL Integration Test

`test_live_postgres_end_to_end_confirmation_and_history` in `tests/test_ledger.py` runs against a real PostgreSQL instance when `TEST_DATABASE_URL` is exported:

```powershell
$env:TEST_DATABASE_URL="postgresql://postgres:postgres@localhost:5432/bolta_bazaar"
backend\.venv\Scripts\python.exe -m pytest tests -v
```

Without `TEST_DATABASE_URL`, pytest skips this test cleanly (`36 passed, 1 skipped` locally).

## Frontend Build & Bundle Verification

```powershell
npm.cmd --prefix frontend run build
```

This runs TypeScript type checking (`tsc -b`) and Vite production bundling (`vite build`) into `frontend/dist/`.

## Known Testing Limitations

- **Mocked vs. Live PostgreSQL Locally:** On machines without Docker Desktop or a local PostgreSQL instance, `test_ledger.py` validates SQL flows against an in-memory `FakeConnection` harness while `test_live_postgres_end_to_end_confirmation_and_history` skips unless `TEST_DATABASE_URL` is set.
- **Web Speech API & Audio Hardware:** Browser `SpeechRecognition` relies on browser vendor engines (`Chrome`/`Edge` over HTTPS) and live microphone audio; automated CI runs verify TypeScript compilation and API/ledger behaviour rather than live acoustic speech capture.
