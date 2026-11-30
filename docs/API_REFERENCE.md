# API Reference

All endpoints are served from FastAPI (`backend/main.py`, version `0.2.1`). Request and response models in `backend/schemas.py` enforce `ConfigDict(extra="forbid")`.

## Error Format

Business, validation, and database unavailability errors return JSON in the following shape:

```json
{
  "error": {
    "code": "db_unavailable",
    "message": "Ledger database is currently unavailable. Start PostgreSQL and retry."
  }
}
```

Localized messages are returned in `"hi"`, `"mr"`, or `"en"` depending on the request language.

---

## Endpoints

### 1. Health Check
- **Method & Path:** `GET /api/health`
- **Purpose:** Verifies API readiness, PostgreSQL connectivity, and active parser mode (`gemini`, `groq`, or `local_fallback`).
- **Response (`200`):**
```json
{
  "status": "ok",
  "database": "connected",
  "database_connected": true,
  "parser_mode": "local_fallback"
}
```

---

### 2. Settings
- **Method & Path:** `GET /api/settings`
- **Purpose:** Returns persisted shopkeeper language (`"hi" | "mr" | "en"`) and onboarding flag (falls back to in-memory defaults if DB is disconnected).
- **Method & Path:** `PATCH /api/settings`
- **Request Body:** `{ "language": "en", "onboarding_completed": true }` (both fields optional)

---

### 3. Parse Voice Transcript (Read-Only)
- **Method & Path:** `POST /api/voice/parse`
- **Database Mutation:** **Never** (`db_mutated` is always `false`).
- **Request Body (`VoiceParseRequest`):**
```json
{
  "transcript": "250 rupees to Ramesh",
  "language_hint": "en",
  "selected_customer_id": null,
  "clarification_context": null
}
```
- **Response (`200`, `VoiceDraftResponse`):**
  - `draft_id`: UUID string reused as `idempotency_key` if confirmed.
  - `parser_mode`: `"local_fallback" | "gemini" | "groq"`.
  - `extraction`: `LLMExtractionResult` (`intent`, `customer_name`, `amount`, `transaction_type`, `language_detected`, `confidence`, `needs_clarification`, `clarification_question`).
  - `amount_paise` & `formatted_amount` (e.g., `25000` / `"₹250"`).
  - `requires_confirmation`: `true` only when ready to confirm.
  - `pending_clarification` & `clarification_reason`: populated for multi-turn clarification (`missing_field`: `"customer" | "amount" | "direction"`).
  - `disambiguation_required` + `customer_candidates`: populated when multiple customers match.
  - `target_disambiguation_required` + `target_candidates`: populated for ambiguous `CORRECTION` / `UNDO` targets.
  - `mixed_actions`, `balance_query_result`, `daily_summary`, `reminder_draft`: populated for their respective intents.
- **Error Responses:** `400` (`invalid_input` on blank transcript), `422` (Pydantic schema validation error).

---

### 4. Confirm & Persist Transaction
- **Method & Path:** `POST /api/transactions/confirm`
- **Purpose:** Validates the approved draft and commits ledger mutations atomically in PostgreSQL. Rejects unexpected fields (such as client-supplied balances or raw `amount_paise`).
- **Request Body (`ConfirmTransactionRequest`):**
```json
{
  "intent": "CREDIT_GIVEN",
  "raw_transcript": "Sharma ji ne 500 rupaye udhaar liye.",
  "customer_name": "Sharma ji",
  "selected_customer_id": null,
  "amount": 500,
  "mixed_actions": null,
  "target_transaction_id": null,
  "idempotency_key": "8f278580-36d3-43f6-8f8b-d056091e6b6b",
  "language": "hi"
}
```
  - Supported `intent`: `"CREDIT_GIVEN"`, `"PAYMENT_RECEIVED"`, `"CASH_SALE"`, `"MIXED_TRANSACTION"`, `"CORRECTION"`, `"UNDO"`.
- **Response (`200`, `ConfirmTransactionResponse`):**
  - Returns `status` (`"saved"` or `"duplicate_ignored"`), `action` (`"CREATE" | "CORRECT" | "UNDO"`), `transaction_id`, `voided_transaction_id`, `customer_id`, `balance_paise`, `formatted_balance`, `batch_id`, `saved_transaction_ids`, and `spoken_confirmation`.
- **Error Responses:**
  - `400`: Business rule error (`missing_amount`, `missing_customer`, `customer_not_found`, `no_active_transaction`, `matching_transaction_not_found`, `already_voided`, `ambiguous_mixed_transaction`).
  - `409`: Ambiguous customer (`candidates` list) or ambiguous correction/undo target (`target_candidates` list).
  - `503`: `db_unavailable`.

---

### 5. Customers, History & WhatsApp Reminders
- **`GET /api/customers?q=<optional_search>`** (`200` / `503`): Lists customers ordered by computed integer-paise balance and recency.
- **`GET /api/customers/{customer_id}/history`** (`200` / `404` / `503`): Returns `CustomerSummary` plus append-only `transactions` list with `status`: `"active" | "voided" | "corrected"`, `voided_at`, `supersedes_id`, and `superseded_by_id`.
- **`PATCH /api/customers/{customer_id}/phone`** (`200` / `400` `invalid_phone` / `404` / `503`): Validates and saves a 10-digit Indian phone number (strips `+91` / spaces / dashes).
- **`POST /api/customers/{customer_id}/reminder?language=hi`** (`200` / `404` / `503`): Generates a localized reminder preview (`message`) and `https://wa.me/91<10-digits>?text=...` URL only if `balance_paise > 0` and phone is valid (`whatsapp_url` is `null` otherwise).

---

### 6. Last Active Transaction & Daily Summary
- **`GET /api/transactions/last?customer_id=<optional_uuid>`** (`200` / `503`): Returns the most recent non-voided transaction (`{ "transaction": ... }`).
- **`GET /api/summary/daily?date=YYYY-MM-DD&language=hi`** (`200` / `503`): Returns `DailySummaryResponse` computed over `Asia/Kolkata` day boundaries (`credit_given_today_paise`, `payments_received_today_paise`, `cash_sales_today_paise`, `transaction_count_today`, `active_customers_count`, `total_outstanding_paise`, and localized `spoken_summary`).
