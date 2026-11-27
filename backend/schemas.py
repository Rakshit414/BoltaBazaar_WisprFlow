"""Strict Pydantic v2 schemas for LLM output and API requests/responses."""

from __future__ import annotations

import math
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

IntentType = Literal[
    "CREDIT_GIVEN",
    "PAYMENT_RECEIVED",
    "CASH_SALE",
    "MIXED_TRANSACTION",
    "CORRECTION",
    "UNDO",
    "BALANCE_QUERY",
    "LIST_OUTSTANDING",
    "STOCK_ADD",
    "STOCK_QUERY",
    "REMINDER_DRAFT",
    "DAILY_SUMMARY",
    "UNKNOWN",
]

TransactionType = Literal["CREDIT_GIVEN", "PAYMENT_RECEIVED", "CASH_SALE"]
LanguageDetected = Literal["hi", "mr", "en", "mixed"]
AppLanguage = Literal["hi", "mr", "en"]
ParserMode = Literal["gemini", "groq", "local_fallback"]


class LLMExtractionResult(BaseModel):
    """Strict schema every LLM or local fallback response must satisfy."""

    model_config = ConfigDict(extra="forbid")

    intent: IntentType
    customer_name: Optional[str] = None
    amount: Optional[float] = Field(default=None, ge=0)
    transaction_type: Optional[TransactionType] = None
    language_detected: LanguageDetected = "hi"
    confidence: float = Field(ge=0.0, le=1.0)
    needs_clarification: bool = False
    clarification_question: Optional[str] = None

    @field_validator("amount")
    @classmethod
    def validate_finite_amount(cls, value: Optional[float]) -> Optional[float]:
        if value is not None and (math.isnan(value) or math.isinf(value)):
            raise ValueError("amount must be finite")
        return value

    @field_validator("customer_name", "clarification_question")
    @classmethod
    def normalize_blank_strings(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        stripped = value.strip()
        return stripped if stripped else None


class VoiceParseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transcript: str = Field(min_length=1, max_length=1000)
    language_hint: Optional[AppLanguage] = None


class VoiceDraftResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parser_mode: ParserMode
    extraction: LLMExtractionResult
    amount_paise: Optional[int] = None
    formatted_amount: Optional[str] = None
    normalized_customer_name: Optional[str] = None
    requires_confirmation: bool
    readback_text: str
    db_mutated: Literal[False] = False


class SettingsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: AppLanguage
    onboarding_completed: bool


class SettingsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: Optional[AppLanguage] = None
    onboarding_completed: Optional[bool] = None
