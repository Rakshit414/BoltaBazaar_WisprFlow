# Architecture

Bolta Bazaar follows a thin, safety-first architecture designed to turn natural Indian shopkeeper speech into verified PostgreSQL ledger entries without letting AI logic compute money or write unconfirmed transactions.

## High-Level System Flow

```mermaid
flowchart TB
    subgraph Client ["Browser (Vercel / Vite React App)"]
        UI["Talk / Customers / Summary UI"]
        MicCal["Optional Mic Check<br/>(getUserMedia + AudioContext)"]
        WebSpeech["Web Speech API<br/>(SpeechRecognition + SpeechSynthesis)"]
    end

    subgraph API ["FastAPI Backend (Render / Python 3.13.5)"]
        Parse["POST /api/voice/parse<br/>(Read-only draft builder)"]
        VoiceMod["backend/voice.py<br/>(Local fallback + optional Gemini/Groq JSON)"]
        Utils["backend/utils.py<br/>(Integer paise & name normalization)"]
        Confirm["POST /api/transactions/confirm<br/>(Explicit save handler)"]
        LedgerMod["backend/ledger.py<br/>(Atomic ledger & audit engine)"]
        CustMod["backend/customers.py<br/>(Normalized + fuzzy matching)"]
    end

    subgraph DB ["PostgreSQL 16 (Neon / Docker PG)"]
        Tables[("customers · transactions<br/>audit_logs · settings")]
    end

    UI --> WebSpeech
    UI --> MicCal
    WebSpeech --> Parse
    Parse --> VoiceMod --> Utils
    Parse -->|Returns draft + db_mutated=false| UI
    UI -->|Explicit Haan / Sahi Hai| Confirm
    Confirm --> LedgerMod --> CustMod --> Tables
```

## Frontend / Backend Responsibilities

| Layer | Modules | Responsibilities |
|---|---|---|
| **UI & Voice Capture** | `frontend/src/pages/Talk.tsx`, `Customers.tsx`, `Summary.tsx`, `services/voice.ts` | Language switching (`hi`, `mr`, `en`), optional `MicCalibration` check, browser `SpeechRecognition` (`hi-IN`, `mr-IN`, `en-IN`), spoken `SpeechSynthesis` confirmation read-back, and demo fallback phrase tray. |
| **API Client** | `frontend/src/services/api.ts` | Calls `VITE_API_URL` endpoints, maps `409` candidate/target ambiguity payloads into interactive disambiguation lists, and sends `idempotency_key` (`draft_id`) on confirmation. |
| **Voice Extraction** | `backend/voice.py` | Extracts structured `LLMExtractionResult` via Gemini Flash / Groq JSON mode (if API key configured) or deterministic regex/token fallback (`local_fallback`), merges multi-turn clarification replies (`missing_field`: `customer`, `amount`, `direction`), and classifies `clarification_reason`. |
| **Normalization** | `backend/utils.py` | Converts Devanagari/Latin numerals, colloquial terms (*derh sau* -> `15000`, *dhai sau* -> `25000`, *sava*, *sadhe*), strips customer honorifics (*ji*, *bhai*, *sahab*, etc.), formats Indian rupee groupings, and validates 10-digit WhatsApp phone numbers. |
| **Ledger Engine** | `backend/ledger.py`, `backend/customers.py` | Executes all financial writes strictly inside atomic transactions (`conn.transaction()`), enforces integer-paise arithmetic, resolves/locks customers (`pg_advisory_xact_lock`), voids superseded entries, and computes balances & `Asia/Kolkata` daily summaries. |

## Voice Processing & Clarification Pipeline

1. **Speech Input:** Primary capture via browser `SpeechRecognition` (with 10-second timeout protection, `speech-network` vs hardware-capture error separation, and 1500ms duplicate `onFinal` suppression).
2. **Transcript Parsing (`POST /api/voice/parse`):**
   - If `clarification_context` is supplied from the previous turn, `merge_clarification_reply` combines the reply with preserved `pending_customer_name`, `pending_amount_paise`, or `pending_transaction_type`.
   - `classify_clarification_reason` categorizes incomplete utterances into `ambiguous_direction`, `missing_customer`, `missing_amount`, `incomplete_sentence`, or `unrecognized_speech` so partial utterances (e.g., `"250 rupees to Ramesh"`) ask targeted follow-up questions rather than guessing direction.
3. **Database Preview Lookups (Read-Only):** When DB is reachable and extraction is complete, `/api/voice/parse` performs read-only lookups for customer candidates, correction/undo target candidates, balance queries, daily summaries, or WhatsApp reminder drafts (`db_mutated` is always `False`).
4. **Explicit Confirmation (`POST /api/transactions/confirm`):** Triggered only when the shopkeeper taps **Sahi Hai** or says **"Haan"** (or clicks a customer/target/direction selection leading to confirmation).

## Financial Calculation Boundaries

- Optional LLM providers (`Gemini` / `Groq`) are never given write access or balance-calculation responsibility; their output is strictly validated by `LLMExtractionResult` (`ConfigDict(extra="forbid")`), and amounts are re-normalized deterministically in `backend/utils.py`.
- All customer balances (`CREDIT_GIVEN - PAYMENT_RECEIVED`, excluding `voided_at IS NOT NULL` and `CASH_SALE`) and daily totals are summed in Python/PostgreSQL using integer `BIGINT` paise (`100 paise = ₹1`).
