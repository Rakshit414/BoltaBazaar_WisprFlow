"""FastAPI application entrypoint for Bolta Bazaar (Day 2.1 Reliability)."""

from __future__ import annotations

from datetime import date
import os
from contextlib import asynccontextmanager
from typing import Optional
from uuid import UUID

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from customers import (
    get_customer_by_id,
    list_customers_with_balances,
    resolve_customer_match,
    update_customer_phone,
)
from database import check_db_health, ensure_schema_initialized, get_connection, init_schema
from ledger import (
    AmbiguousCustomerError,
    AmbiguousTargetTransactionError,
    LedgerBusinessError,
    confirm_transaction,
    get_customer_history,
    get_daily_summary,
    get_last_active_transaction,
    resolve_target_preview,
)
from schemas import (
    AppLanguage,
    ClarificationContext,
    ConfirmTransactionRequest,
    ConfirmTransactionResponse,
    CustomerCandidate,
    CustomerHistoryResponse,
    CustomerPhoneUpdateRequest,
    CustomerSummary,
    DailySummaryResponse,
    LLMExtractionResult,
    LastTransactionResponse,
    MixedActionPreview,
    ReminderDraftResponse,
    SettingsResponse,
    SettingsUpdateRequest,
    TargetTransactionPreview,
    VoiceDraftResponse,
    VoiceParseRequest,
)
from utils import (
    build_whatsapp_reminder_message,
    build_whatsapp_url,
    extract_correction_amounts,
    format_inr_from_paise,
    normalize_amount_paise,
    normalize_customer_name,
    normalize_whatsapp_phone,
    rupees_to_paise,
)
from voice import (
    build_balance_readback,
    build_disambiguation_readback,
    build_readback_text,
    build_target_disambiguation_readback,
    classify_clarification_reason,
    merge_clarification_reply,
    parse_mixed_clauses,
    parse_voice_transcript,
)

# Safe in-memory fallback when starting without PostgreSQL configured
_DEFAULT_SETTINGS = {"language": "hi", "onboarding_completed": False}


def localized_error(code: str, lang: AppLanguage = "hi") -> dict[str, str]:
    messages = {
        "invalid_input": {
            "hi": "Kuch samajh nahi aaya. Phir se boliye.",
            "mr": "Kahi samajle nahi. Punha bola.",
            "en": "Could not understand that. Please try again.",
        },
        "db_unavailable": {
            "hi": "Khata database abhi connect nahi hai. PostgreSQL chalu karein ya thodi der baad koshish karein.",
            "mr": "Khata database sadhya connect nahi. PostgreSQL suru kara kinva nantar prayatna kara.",
            "en": "Ledger database is currently unavailable. Start PostgreSQL and retry.",
        },
        "missing_amount": {
            "hi": "Rashi samajh nahi aayi. Kripya rupaye phir se bolein.",
            "mr": "Rakkam samajli nahi. Krupaya rupaye punha bola.",
            "en": "Amount was not clear. Please repeat the rupees.",
        },
        "missing_customer": {
            "hi": "Grahak ka naam nahi mila. Naam phir se bolein.",
            "mr": "Grahakache naav milale nahi. Naav punha bola.",
            "en": "Customer name is missing. Please repeat the customer name.",
        },
        "customer_not_found": {
            "hi": "Yeh grahak khate mein nahi mila.",
            "mr": "Ha grahak khatyat sapadla nahi.",
            "en": "Customer was not found in the ledger.",
        },
        "no_active_transaction": {
            "hi": "Badalne ya hatane ke liye koi pichla transaction nahi mila.",
            "mr": "Badalnyasathi kinva kadhnyasathi magil nond milali nahi.",
            "en": "No active transaction found to update or undo.",
        },
        "matching_transaction_not_found": {
            "hi": "Is rashi ki koi active entry nahi mili. Kripya grahak aur rashi check karein.",
            "mr": "Ya rakkamechi kontihi sakriya nond sapadli nahi. Krupaya tapasa.",
            "en": "No matching active transaction found for that amount.",
        },
        "already_voided": {
            "hi": "Yeh transaction pehle hi hataya ya badla ja chuka hai.",
            "mr": "Hi nond aadhi radda kinva badalali aahe.",
            "en": "This transaction has already been voided.",
        },
        "ambiguous_customer": {
            "hi": "Ek se zyada grahak mile. Sahi grahak chunein.",
            "mr": "Ekahun adhik grahak sapadle. Yogya grahak nivda.",
            "en": "Multiple matching customers found. Please select one.",
        },
        "ambiguous_target_transaction": {
            "hi": "Ek se zyada entries mili hain. Sahi transaction chunein.",
            "mr": "Ekahun adhik nondi sapadlya. Yogya nond nivda.",
            "en": "Multiple matching transactions found. Please select the exact entry.",
        },
        "ambiguous_mixed_transaction": {
            "hi": "Dono len-den saaf nahi hain. Kripya rashi aur udhaar/jama phir se bolein.",
            "mr": "Donhi vyavahar spashṭa nahit. Krupaya rakkam punha bola.",
            "en": "Both transaction amounts and types must be clear. Please repeat.",
        },
        "invalid_phone": {
            "hi": "Mobile number sahi nahi hai. Kripya 10 ankon ka valid number daalein.",
            "mr": "Mobile number yogya nahi. Krupaya 10 anki valid number taka.",
            "en": "Phone number is invalid. Please enter a valid 10-digit mobile number.",
        },
    }
    bucket = messages.get(code, messages["invalid_input"])
    return {
        "code": code,
        "message": bucket.get(lang, bucket["hi"]),
    }


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ok, _ = check_db_health()
    if ok:
        try:
            init_schema()
        except Exception:
            pass
    yield


app = FastAPI(
    title="Bolta Bazaar API",
    version="0.2.1",
    description="Voice-first digital munshi backend (Day 2.1 Reliability)",
    lifespan=lifespan,
)

raw_frontend_urls = os.getenv("FRONTEND_URL", "http://localhost:5173")
parsed_origins = [
    origin.strip().rstrip("/")
    for origin in raw_frontend_urls.split(",")
    if origin.strip()
]
allowed_origins = list(
    {
        *parsed_origins,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    }
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _to_candidate(row: dict) -> CustomerCandidate:
    bal = int(row["balance_paise"])
    return CustomerCandidate(
        id=str(row["id"]),
        name=row["name"],
        balance_paise=bal,
        formatted_balance=format_inr_from_paise(bal),
    )


def _build_reminder_draft(customer_row: dict, lang: AppLanguage) -> ReminderDraftResponse:
    bal = int(customer_row["balance_paise"])
    fmt_bal = format_inr_from_paise(bal)
    raw_phone = customer_row.get("phone")
    norm_phone = normalize_whatsapp_phone(raw_phone)
    phone_valid = norm_phone is not None
    has_pending = bal > 0
    msg = build_whatsapp_reminder_message(customer_row["name"], bal, lang)

    status_reason: Optional[str] = None
    whatsapp_url: Optional[str] = None
    if not has_pending:
        status_reason = (
            "No pending balance to remind."
            if lang == "en"
            else "Koi udhaar baaki nahi hai."
            if lang == "hi"
            else "Konte hi udhar baki nahi."
        )
    elif not phone_valid:
        status_reason = (
            "Missing or invalid phone number. Add a valid 10-digit mobile number."
            if lang == "en"
            else "Phone number nahi hai ya galat hai. Kripya 10 ankon ka number jodein."
            if lang == "hi"
            else "Phone number nahi kinva chukicha aahe. Krupaya 10 anki number joda."
        )
    else:
        whatsapp_url = build_whatsapp_url(norm_phone, msg)

    return ReminderDraftResponse(
        customer_id=str(customer_row["id"]),
        customer_name=customer_row["name"],
        balance_paise=bal,
        formatted_balance=fmt_bal,
        phone=raw_phone,
        phone_valid=phone_valid,
        has_pending_balance=has_pending,
        message=msg,
        whatsapp_url=whatsapp_url,
        status_reason=status_reason,
    )


@app.get("/api/health")
def health_check() -> dict[str, object]:
    db_ok, db_status = check_db_health()
    if db_ok:
        ensure_schema_initialized()
    llm_provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    has_llm_key = bool(
        os.getenv("GEMINI_API_KEY", "").strip()
        or os.getenv("GROQ_API_KEY", "").strip()
    )
    return {
        "status": "ok",
        "database": db_status,
        "database_connected": db_ok,
        "parser_mode": llm_provider if has_llm_key else "local_fallback",
    }


@app.get("/api/settings", response_model=SettingsResponse)
def get_settings() -> SettingsResponse:
    db_ok, _ = check_db_health()
    if db_ok:
        ensure_schema_initialized()
        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT language, onboarding_completed FROM settings WHERE id = 1;")
                    row = cur.fetchone()
                    if row:
                        return SettingsResponse(
                            language=row["language"],
                            onboarding_completed=row["onboarding_completed"],
                        )
        except Exception:
            pass
    return SettingsResponse(**_DEFAULT_SETTINGS)


@app.patch("/api/settings", response_model=SettingsResponse)
def update_settings(payload: SettingsUpdateRequest) -> SettingsResponse:
    if payload.language is not None:
        _DEFAULT_SETTINGS["language"] = payload.language
    if payload.onboarding_completed is not None:
        _DEFAULT_SETTINGS["onboarding_completed"] = payload.onboarding_completed

    db_ok, _ = check_db_health()
    if db_ok:
        ensure_schema_initialized()
        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO settings (id, language, onboarding_completed, updated_at)
                        VALUES (1, %(language)s, %(onboarding_completed)s, NOW())
                        ON CONFLICT (id) DO UPDATE SET
                            language = COALESCE(%(language)s, settings.language),
                            onboarding_completed = COALESCE(%(onboarding_completed)s, settings.onboarding_completed),
                            updated_at = NOW()
                        RETURNING language, onboarding_completed;
                        """,
                        {
                            "language": _DEFAULT_SETTINGS["language"],
                            "onboarding_completed": _DEFAULT_SETTINGS["onboarding_completed"],
                        },
                    )
                    row = cur.fetchone()
                conn.commit()
                if row:
                    return SettingsResponse(
                        language=row["language"],
                        onboarding_completed=row["onboarding_completed"],
                    )
        except Exception:
            pass
    return SettingsResponse(**_DEFAULT_SETTINGS)


@app.post("/api/voice/parse", response_model=VoiceDraftResponse)
async def parse_voice(payload: VoiceParseRequest):
    """Read-only endpoint: parses speech transcript into a validated draft. Never mutates DB."""
    transcript = payload.transcript.strip()
    lang: AppLanguage = payload.language_hint or "hi"
    if not transcript:
        return JSONResponse(status_code=400, content={"error": localized_error("invalid_input", lang)})

    extraction, parser_mode = await parse_voice_transcript(transcript, payload.language_hint)
    effective_transcript = transcript
    pending_clarification: Optional[ClarificationContext] = None

    # Handle multi-turn clarification replies ("500 rupees given." -> "Veda")
    if payload.clarification_context is not None and (
        extraction.needs_clarification or extraction.intent == "UNKNOWN"
    ):
        merged = merge_clarification_reply(
            transcript, payload.clarification_context, payload.language_hint
        )
        if merged is not None:
            extraction, amount_paise, effective_transcript = merged
        else:
            # Keep pending clarification context and re-prompt clearly
            pending_clarification = payload.clarification_context
            amount_paise = payload.clarification_context.pending_amount_paise
            reprompt = None
            if payload.clarification_context.missing_field == "direction":
                from voice import _clarification_prompt

                reprompt = _clarification_prompt(
                    extraction.language_detected,
                    "direction",
                    customer_name=payload.clarification_context.pending_customer_name,
                    amount_paise=amount_paise,
                )
            extraction = LLMExtractionResult(
                intent=payload.clarification_context.pending_intent,
                customer_name=payload.clarification_context.pending_customer_name,
                amount=(amount_paise / 100) if amount_paise else None,
                transaction_type=payload.clarification_context.pending_transaction_type,
                language_detected=extraction.language_detected,
                confidence=0.55,
                needs_clarification=True,
                clarification_question=reprompt
                or extraction.clarification_question
                or build_readback_text(
                    LLMExtractionResult(
                        intent=payload.clarification_context.pending_intent,
                        language_detected=extraction.language_detected,
                        confidence=0.55,
                        needs_clarification=True,
                        clarification_question=None,
                    ),
                    None,
                ),
            )
    else:
        # Always prefer deterministic Python normalization for colloquial amounts when present
        if extraction.intent in {"MIXED_TRANSACTION", "UNKNOWN", "UNDO", "BALANCE_QUERY", "DAILY_SUMMARY", "REMINDER_DRAFT"} or (
            extraction.needs_clarification and extraction.amount is None
        ):
            amount_paise = None
        elif extraction.intent == "CORRECTION":
            _, new_paise = extract_correction_amounts(effective_transcript)
            amount_paise = new_paise
        else:
            amount_paise = normalize_amount_paise(effective_transcript)

        if (
            amount_paise is None
            and extraction.intent not in {"UNDO", "BALANCE_QUERY", "DAILY_SUMMARY", "REMINDER_DRAFT"}
            and not (extraction.needs_clarification and extraction.amount is None)
            and extraction.amount is not None
            and extraction.amount > 0
        ):
            amount_paise = rupees_to_paise(extraction.amount)

    # Construct pending_clarification if a single slot (direction, customer, or amount) is missing
    if pending_clarification is None and extraction.needs_clarification:
        if (
            extraction.customer_name is not None
            and amount_paise is not None
            and amount_paise > 0
            and extraction.transaction_type is None
        ):
            pending_clarification = ClarificationContext(
                pending_intent="UNKNOWN",
                pending_customer_name=extraction.customer_name,
                pending_amount_paise=amount_paise,
                missing_field="direction",
                original_transcript=effective_transcript,
            )
        elif (
            extraction.intent in {"CREDIT_GIVEN", "PAYMENT_RECEIVED"}
            and extraction.customer_name is None
            and amount_paise is not None
            and amount_paise > 0
        ):
            pending_clarification = ClarificationContext(
                pending_intent=extraction.intent,
                pending_transaction_type=extraction.transaction_type,
                pending_amount_paise=amount_paise,
                missing_field="customer",
                original_transcript=effective_transcript,
            )
        elif (
            extraction.intent in {"CREDIT_GIVEN", "PAYMENT_RECEIVED", "CASH_SALE"}
            and extraction.customer_name is not None
            and amount_paise is None
        ):
            pending_clarification = ClarificationContext(
                pending_intent=extraction.intent,
                pending_transaction_type=extraction.transaction_type,
                pending_customer_name=extraction.customer_name,
                missing_field="amount",
                original_transcript=effective_transcript,
            )

    clarification_reason = classify_clarification_reason(
        effective_transcript, extraction, amount_paise
    )

    normalized_name = (
        normalize_customer_name(extraction.customer_name)
        if extraction.customer_name
        else None
    )
    formatted_amount = format_inr_from_paise(amount_paise) if amount_paise is not None else None
    mixed_actions: list[MixedActionPreview] = []
    if extraction.intent == "MIXED_TRANSACTION" and not extraction.needs_clarification:
        parsed_pairs, is_ambig = parse_mixed_clauses(effective_transcript)
        if not is_ambig and len(parsed_pairs) >= 2:
            mixed_actions = [
                MixedActionPreview(
                    transaction_type=tx_t,
                    amount_paise=amt_p,
                    formatted_amount=format_inr_from_paise(amt_p),
                )
                for tx_t, amt_p in parsed_pairs
            ]
        else:
            if extraction.credit_added and extraction.credit_added > 0:
                cp = rupees_to_paise(extraction.credit_added)
                mixed_actions.append(
                    MixedActionPreview(
                        transaction_type="CREDIT_GIVEN",
                        amount_paise=cp,
                        formatted_amount=format_inr_from_paise(cp),
                    )
                )
            if extraction.cash_received and extraction.cash_received > 0:
                pp = rupees_to_paise(extraction.cash_received)
                mixed_actions.append(
                    MixedActionPreview(
                        transaction_type="PAYMENT_RECEIVED",
                        amount_paise=pp,
                        formatted_amount=format_inr_from_paise(pp),
                    )
                )

    requires_confirmation = (
        not extraction.needs_clarification
        and (
            extraction.intent in {"CREDIT_GIVEN", "PAYMENT_RECEIVED", "CASH_SALE", "CORRECTION", "UNDO"}
            or (extraction.intent == "MIXED_TRANSACTION" and len(mixed_actions) >= 2)
        )
    )
    readback_text = build_readback_text(extraction, amount_paise)

    disambiguation_required = False
    customer_candidates: list[CustomerCandidate] = []
    matched_customer: Optional[CustomerCandidate] = None
    target_disambiguation_required = False
    target_candidates: list[TargetTransactionPreview] = []
    target_transaction: Optional[TargetTransactionPreview] = None
    balance_query_result: Optional[CustomerCandidate] = None
    daily_summary: Optional[DailySummaryResponse] = None
    reminder_draft: Optional[ReminderDraftResponse] = None

    db_ok, _ = check_db_health()
    if db_ok and not extraction.needs_clarification:
        ensure_schema_initialized()
        try:
            with get_connection() as conn:
                matched_customer_row = None
                if extraction.intent == "DAILY_SUMMARY":
                    summary_lang: AppLanguage = (
                        extraction.language_detected
                        if extraction.language_detected in {"hi", "mr", "en"}
                        else lang
                    )
                    daily_summary = get_daily_summary(conn, lang=summary_lang)
                    readback_text = daily_summary.spoken_summary
                elif payload.selected_customer_id is not None:
                    chosen = get_customer_by_id(conn, payload.selected_customer_id)
                    if chosen:
                        matched_customer_row = chosen
                        matched_customer = _to_candidate(chosen)
                elif extraction.customer_name:
                    all_customers = list_customers_with_balances(conn)
                    status_match, candidates = resolve_customer_match(
                        extraction.customer_name, all_customers
                    )
                    if status_match == "ambiguous":
                        disambiguation_required = True
                        customer_candidates = [_to_candidate(c) for c in candidates]
                        requires_confirmation = False
                        readback_text = build_disambiguation_readback(
                            extraction.customer_name,
                            [c.name for c in customer_candidates],
                            extraction.language_detected,
                        )
                    elif status_match == "matched":
                        matched_customer_row = candidates[0]
                        matched_customer = _to_candidate(candidates[0])

                if extraction.intent == "BALANCE_QUERY" and not disambiguation_required:
                    if matched_customer is not None:
                        balance_query_result = matched_customer
                        readback_text = build_balance_readback(
                            matched_customer.name,
                            matched_customer.balance_paise,
                            extraction.language_detected,
                        )
                    elif extraction.customer_name:
                        readback_text = localized_error("customer_not_found", lang)["message"]

                if extraction.intent == "REMINDER_DRAFT" and not disambiguation_required:
                    if matched_customer_row is not None:
                        rem_lang: AppLanguage = (
                            extraction.language_detected
                            if extraction.language_detected in {"hi", "mr", "en"}
                            else lang
                        )
                        reminder_draft = _build_reminder_draft(matched_customer_row, rem_lang)
                        readback_text = reminder_draft.status_reason or reminder_draft.message
                    elif extraction.customer_name:
                        readback_text = localized_error("customer_not_found", lang)["message"]

                if extraction.intent in {"CORRECTION", "UNDO"} and not disambiguation_required:
                    if extraction.customer_name and matched_customer is None:
                        requires_confirmation = False
                        readback_text = localized_error("customer_not_found", lang)["message"]
                    else:
                        target_cid = matched_customer.id if matched_customer else None
                        resolved_target, resolved_candidates = resolve_target_preview(
                            conn, extraction.intent, effective_transcript, target_cid
                        )
                        if resolved_target is not None:
                            target_transaction = resolved_target
                        elif resolved_candidates:
                            target_disambiguation_required = True
                            target_candidates = resolved_candidates
                            requires_confirmation = False
                            readback_text = build_target_disambiguation_readback(
                                extraction.language_detected
                            )
                        else:
                            requires_confirmation = False
                            old_paise, _ = extract_correction_amounts(effective_transcript)
                            err_code = (
                                "matching_transaction_not_found"
                                if extraction.intent == "CORRECTION" and old_paise is not None
                                else "no_active_transaction"
                            )
                            readback_text = localized_error(err_code, lang)["message"]
        except Exception:
            pass

    return VoiceDraftResponse(
        parser_mode=parser_mode,
        extraction=extraction,
        amount_paise=amount_paise,
        formatted_amount=formatted_amount,
        normalized_customer_name=normalized_name,
        requires_confirmation=requires_confirmation,
        disambiguation_required=disambiguation_required,
        customer_candidates=customer_candidates,
        matched_customer=matched_customer,
        target_disambiguation_required=target_disambiguation_required,
        target_candidates=target_candidates,
        target_transaction=target_transaction,
        balance_query_result=balance_query_result,
        daily_summary=daily_summary,
        mixed_actions=mixed_actions,
        reminder_draft=reminder_draft,
        pending_clarification=pending_clarification,
        clarification_reason=clarification_reason,
        resolved_transcript=effective_transcript,
        readback_text=readback_text,
        db_mutated=False,
    )


@app.post("/api/transactions/confirm", response_model=ConfirmTransactionResponse)
def confirm_transaction_endpoint(payload: ConfirmTransactionRequest):
    """Explicit confirmation endpoint: validates draft and persists atomically to PostgreSQL."""
    lang: AppLanguage = payload.language
    db_ok, _ = check_db_health()
    if not db_ok:
        return JSONResponse(status_code=503, content={"error": localized_error("db_unavailable", lang)})
    ensure_schema_initialized()

    try:
        with get_connection() as conn:
            return confirm_transaction(conn, payload)
    except AmbiguousCustomerError as exc:
        return JSONResponse(
            status_code=409,
            content={
                "error": localized_error("ambiguous_customer", lang),
                "candidates": [_to_candidate(c).model_dump() for c in exc.candidates],
            },
        )
    except AmbiguousTargetTransactionError as exc:
        return JSONResponse(
            status_code=409,
            content={
                "error": localized_error("ambiguous_target_transaction", lang),
                "target_candidates": [c.model_dump() for c in exc.candidates],
            },
        )
    except LedgerBusinessError as exc:
        return JSONResponse(
            status_code=400,
            content={"error": localized_error(exc.code, lang)},
        )
    except Exception:
        return JSONResponse(
            status_code=500,
            content={"error": localized_error("db_unavailable", lang)},
        )


@app.get("/api/customers", response_model=list[CustomerSummary])
def list_customers(q: Optional[str] = Query(default=None)):
    """Return real customer balances calculated from active ledger rows."""
    db_ok, _ = check_db_health()
    if not db_ok:
        return JSONResponse(status_code=503, content={"error": localized_error("db_unavailable", "hi")})
    ensure_schema_initialized()

    with get_connection() as conn:
        rows = list_customers_with_balances(conn, q)
    return [
        CustomerSummary(
            id=row["id"],
            name=row["name"],
            phone=row.get("phone"),
            balance_paise=row["balance_paise"],
            formatted_balance=row["formatted_balance"],
            transaction_count=row["transaction_count"],
            last_transaction_type=row.get("last_transaction_type"),
            last_transaction_amount_paise=row.get("last_transaction_amount_paise"),
            last_transaction_formatted_amount=row.get("last_transaction_formatted_amount"),
            last_transaction_at=row.get("last_transaction_at"),
        )
        for row in rows
    ]


@app.patch("/api/customers/{customer_id}/phone", response_model=CustomerSummary)
def set_customer_phone(customer_id: UUID, payload: CustomerPhoneUpdateRequest):
    """Validate and save a customer's phone number for manual WhatsApp reminders."""
    db_ok, _ = check_db_health()
    if not db_ok:
        return JSONResponse(status_code=503, content={"error": localized_error("db_unavailable", "hi")})
    ensure_schema_initialized()

    normalized_phone = normalize_whatsapp_phone(payload.phone)
    if not normalized_phone:
        return JSONResponse(status_code=400, content={"error": localized_error("invalid_phone", "hi")})

    with get_connection() as conn:
        updated = update_customer_phone(conn, customer_id, normalized_phone)
    if not updated:
        return JSONResponse(status_code=404, content={"error": localized_error("customer_not_found", "hi")})

    return CustomerSummary(
        id=updated["id"],
        name=updated["name"],
        phone=updated.get("phone"),
        balance_paise=updated["balance_paise"],
        formatted_balance=updated["formatted_balance"],
        transaction_count=updated["transaction_count"],
        last_transaction_type=updated.get("last_transaction_type"),
        last_transaction_amount_paise=updated.get("last_transaction_amount_paise"),
        last_transaction_formatted_amount=updated.get("last_transaction_formatted_amount"),
        last_transaction_at=updated.get("last_transaction_at"),
    )


@app.post("/api/customers/{customer_id}/reminder", response_model=ReminderDraftResponse)
def draft_customer_reminder(
    customer_id: UUID,
    language: AppLanguage = Query(default="hi"),
):
    """Generate a localized payment reminder draft and click-to-chat URL (never auto-sends)."""
    db_ok, _ = check_db_health()
    if not db_ok:
        return JSONResponse(status_code=503, content={"error": localized_error("db_unavailable", language)})
    ensure_schema_initialized()

    with get_connection() as conn:
        customer_row = get_customer_by_id(conn, customer_id)
    if not customer_row:
        return JSONResponse(status_code=404, content={"error": localized_error("customer_not_found", language)})

    return _build_reminder_draft(customer_row, language)


@app.get("/api/customers/{customer_id}/history", response_model=CustomerHistoryResponse)
def customer_history(customer_id: UUID):
    """Return customer summary and append-only transaction history."""
    db_ok, _ = check_db_health()
    if not db_ok:
        return JSONResponse(status_code=503, content={"error": localized_error("db_unavailable", "hi")})
    ensure_schema_initialized()

    with get_connection() as conn:
        history = get_customer_history(conn, customer_id)
    if history is None:
        return JSONResponse(status_code=404, content={"error": localized_error("customer_not_found", "hi")})
    return history


@app.get("/api/transactions/last", response_model=LastTransactionResponse)
def last_transaction(customer_id: Optional[UUID] = Query(default=None)):
    """Return the latest non-voided transaction for correction/undo verification."""
    db_ok, _ = check_db_health()
    if not db_ok:
        return JSONResponse(status_code=503, content={"error": localized_error("db_unavailable", "hi")})
    ensure_schema_initialized()

    with get_connection() as conn:
        tx = get_last_active_transaction(conn, customer_id=customer_id)
    return LastTransactionResponse(transaction=tx)


@app.get("/api/summary/daily", response_model=DailySummaryResponse)
def daily_summary(
    date_str: Optional[date] = Query(default=None, alias="date"),
    language: AppLanguage = Query(default="hi"),
):
    """Return real daily totals computed in integer paise using Asia/Kolkata boundaries."""
    db_ok, _ = check_db_health()
    if not db_ok:
        return JSONResponse(status_code=503, content={"error": localized_error("db_unavailable", language)})
    ensure_schema_initialized()

    with get_connection() as conn:
        return get_daily_summary(conn, target_date=date_str, lang=language)
