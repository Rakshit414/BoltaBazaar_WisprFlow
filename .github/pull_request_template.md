## Summary
Brief description of what this PR changes and why.

## Changes Made
- Backend (`backend/`):
- Frontend (`frontend/`):
- Tests (`tests/`):
- Documentation (`docs/` / `README.md`):

## Testing Performed
- [ ] `backend\.venv\Scripts\python.exe -m pytest tests -v` (or `pytest tests -v`)
- [ ] `npm --prefix frontend run build` (`tsc -b && vite build`)
- [ ] Verified live PostgreSQL integration tests (if `TEST_DATABASE_URL` available)

## Checklist
- [ ] All money math remains in integer paise (`BIGINT`) with zero float drift.
- [ ] `POST /api/voice/parse` remains read-only (`db_mutated: false`).
- [ ] No `.env` secrets, API keys, screenshots, or presentation exports are staged.
- [ ] Documentation updated where behaviour or API schemas changed.
