"""FastAPI application entrypoint for Bolta Bazaar (Day 1 Foundation)."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from database import check_db_health, get_connection, init_schema
from schemas import (
    AppLanguage,
    SettingsResponse,
    SettingsUpdateRequest,
    VoiceDraftResponse,
    VoiceParseRequest,
)
from utils import (
    format_inr_from_paise,
    normalize_amount_paise,
    normalize_customer_name,
    rupees_to_paise,
)
from voice import build_readback_text, parse_voice_transcript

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
            "hi": "Khata database abhi connect nahi hai. Thodi der baad koshish karein.",
            "mr": "Khata database sadhya connect nahi. Thodya velane punha prayatna kara.",
            "en": "Ledger database is currently unavailable. Please retry shortly.",
        },
    }
    bucket = messages.get(code, messages["invalid_input"])
    return {
        "code": code,
        "message": bucket.get(lang, bucket["hi"]),
    }


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Initialize schema if PostgreSQL is reachable; never crash startup if absent
    ok, _ = check_db_health()
    if ok:
        try:
            init_schema()
        except Exception:
            pass
    yield


app = FastAPI(
    title="Bolta Bazaar API",
    version="0.1.0",
    description="Voice-first digital munshi backend (Day 1 Foundation)",
    lifespan=lifespan,
)

frontend_origin = os.getenv("FRONTEND_URL", "http://localhost:5173").strip()
allowed_origins = list(
    {
        frontend_origin,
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


@app.get("/api/health")
def health_check() -> dict[str, object]:
    db_ok, db_status = check_db_health()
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
    if not transcript:
        lang = payload.language_hint or "hi"
        return JSONResponse(status_code=400, content={"error": localized_error("invalid_input", lang)})

    extraction, parser_mode = await parse_voice_transcript(transcript, payload.language_hint)

    # Always prefer deterministic Python normalization for colloquial amounts when present
    amount_paise = normalize_amount_paise(transcript)
    if amount_paise is None and extraction.amount is not None and extraction.amount > 0:
        amount_paise = rupees_to_paise(extraction.amount)

    normalized_name = (
        normalize_customer_name(extraction.customer_name)
        if extraction.customer_name
        else None
    )
    formatted_amount = format_inr_from_paise(amount_paise) if amount_paise is not None else None
    requires_confirmation = (
        not extraction.needs_clarification
        and extraction.intent in {"CREDIT_GIVEN", "PAYMENT_RECEIVED", "CASH_SALE", "CORRECTION", "UNDO"}
    )
    readback_text = build_readback_text(extraction, amount_paise)

    return VoiceDraftResponse(
        parser_mode=parser_mode,
        extraction=extraction,
        amount_paise=amount_paise,
        formatted_amount=formatted_amount,
        normalized_customer_name=normalized_name,
        requires_confirmation=requires_confirmation,
        readback_text=readback_text,
        db_mutated=False,
    )
