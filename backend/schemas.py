"""Strict Pydantic v2 schemas for LLM output and API requests/responses."""

from __future__ import annotations

import math
from typing import Literal, Optional
from uuid import UUID, uuid4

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
ConfirmIntentType = Literal[
    "CREDIT_GIVEN",
    "PAYMENT_RECEIVED",
    "CASH_SALE",
    "MIXED_TRANSACTION",
    "CORRECTION",
    "UNDO",
]
LanguageDetected = Literal["hi", "mr", "en", "mixed"]
AppLanguage = Literal["hi", "mr", "en"]
ParserMode = Literal["gemini", "groq", "local_fallback"]


class LLMExtractionResult(BaseModel):
    """Strict schema every LLM or local fallback response must satisfy."""

    model_config = ConfigDict(extra="forbid")

    intent: IntentType
    customer_name: Optional[str] = None
    amount: Optional[float] = Field(default=None, ge=0)
    cash_received: Optional[float] = Field(default=None, ge=0)
    credit_added: Optional[float] = Field(default=None, ge=0)
    transaction_type: Optional[TransactionType] = None
    language_detected: LanguageDetected = "hi"
    confidence: float = Field(ge=0.0, le=1.0)
    needs_clarification: bool = False
    clarification_question: Optional[str] = None

    @field_validator("amount", "cash_received", "credit_added")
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


class CustomerCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    balance_paise: int
    formatted_balance: str


class TargetTransactionPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    customer_id: Optional[str] = None
    customer_name: Optional[str] = None
    type: TransactionType
    amount_paise: int
    formatted_amount: str
    created_at: str


class DailySummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str
    timezone: str = "Asia/Kolkata"
    credit_given_today_paise: int
    formatted_credit_given_today: str
    payments_received_today_paise: int
    formatted_payments_received_today: str
    cash_sales_today_paise: int
    formatted_cash_sales_today: str
    transaction_count_today: int
    active_customers_count: int
    total_outstanding_paise: int
    formatted_total_outstanding: str
    spoken_summary: str


ClarificationReason = Literal[
    "ambiguous_direction",
    "missing_customer",
    "missing_amount",
    "incomplete_sentence",
    "unrecognized_speech",
]


class ClarificationContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pending_intent: IntentType
    pending_transaction_type: Optional[TransactionType] = None
    pending_customer_name: Optional[str] = None
    pending_amount_paise: Optional[int] = Field(default=None, gt=0)
    missing_field: Literal["customer", "amount", "direction"]
    original_transcript: str = Field(min_length=1, max_length=1000)


class VoiceParseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transcript: str = Field(min_length=1, max_length=1000)
    language_hint: Optional[AppLanguage] = None
    selected_customer_id: Optional[UUID] = None
    clarification_context: Optional[ClarificationContext] = None


class MixedActionPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transaction_type: TransactionType
    amount_paise: int
    formatted_amount: str


class MixedActionConfirmInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transaction_type: TransactionType
    amount: float = Field(gt=0)

    @field_validator("amount")
    @classmethod
    def validate_finite_item_amount(cls, value: float) -> float:
        if math.isnan(value) or math.isinf(value):
            raise ValueError("amount must be finite")
        return value


class ReminderDraftResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: str
    customer_name: str
    balance_paise: int
    formatted_balance: str
    phone: Optional[str] = None
    phone_valid: bool
    has_pending_balance: bool
    message: str
    whatsapp_url: Optional[str] = None
    status_reason: Optional[str] = None


class VoiceDraftResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_id: str = Field(default_factory=lambda: str(uuid4()))
    parser_mode: ParserMode
    extraction: LLMExtractionResult
    amount_paise: Optional[int] = None
    formatted_amount: Optional[str] = None
    normalized_customer_name: Optional[str] = None
    requires_confirmation: bool
    disambiguation_required: bool = False
    customer_candidates: list[CustomerCandidate] = Field(default_factory=list)
    matched_customer: Optional[CustomerCandidate] = None
    target_disambiguation_required: bool = False
    target_candidates: list[TargetTransactionPreview] = Field(default_factory=list)
    target_transaction: Optional[TargetTransactionPreview] = None
    balance_query_result: Optional[CustomerCandidate] = None
    daily_summary: Optional[DailySummaryResponse] = None
    mixed_actions: list[MixedActionPreview] = Field(default_factory=list)
    reminder_draft: Optional[ReminderDraftResponse] = None
    pending_clarification: Optional[ClarificationContext] = None
    clarification_reason: Optional[ClarificationReason] = None
    resolved_transcript: Optional[str] = None
    readback_text: str
    db_mutated: Literal[False] = False


class ConfirmTransactionRequest(BaseModel):
    """Explicit confirmation payload. Never accepts client-computed balances or paise."""

    model_config = ConfigDict(extra="forbid")

    intent: ConfirmIntentType
    raw_transcript: str = Field(min_length=1, max_length=1000)
    customer_name: Optional[str] = None
    selected_customer_id: Optional[UUID] = None
    amount: Optional[float] = Field(default=None, gt=0)
    mixed_actions: Optional[list[MixedActionConfirmInput]] = None
    target_transaction_id: Optional[UUID] = None
    idempotency_key: Optional[UUID] = None
    language: AppLanguage = "hi"

    @field_validator("amount")
    @classmethod
    def validate_finite_confirm_amount(cls, value: Optional[float]) -> Optional[float]:
        if value is not None and (math.isnan(value) or math.isinf(value)):
            raise ValueError("amount must be finite")
        return value

    @field_validator("customer_name")
    @classmethod
    def strip_customer_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        stripped = value.strip()
        return stripped if stripped else None


class ConfirmTransactionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["saved", "duplicate_ignored"]
    action: Literal["CREATE", "CORRECT", "UNDO"]
    transaction_id: Optional[str] = None
    voided_transaction_id: Optional[str] = None
    customer_id: Optional[str] = None
    customer_name: Optional[str] = None
    customer_created: bool = False
    transaction_type: Optional[TransactionType] = None
    amount_paise: int
    formatted_amount: str
    balance_paise: Optional[int] = None
    formatted_balance: Optional[str] = None
    batch_id: Optional[str] = None
    saved_transaction_ids: list[str] = Field(default_factory=list)
    spoken_confirmation: str


class CustomerSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    phone: Optional[str] = None
    balance_paise: int
    formatted_balance: str
    transaction_count: int
    last_transaction_type: Optional[TransactionType] = None
    last_transaction_amount_paise: Optional[int] = None
    last_transaction_formatted_amount: Optional[str] = None
    last_transaction_at: Optional[str] = None


class CustomerPhoneUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: str = Field(min_length=1, max_length=32)


class CustomerHistoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: TransactionType
    amount_paise: int
    formatted_amount: str
    raw_transcript: str
    created_at: str
    voided_at: Optional[str] = None
    supersedes_id: Optional[str] = None
    superseded_by_id: Optional[str] = None
    status: Literal["active", "voided", "corrected"]


class CustomerHistoryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer: CustomerSummary
    transactions: list[CustomerHistoryItem]


class LastTransactionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transaction: Optional[TargetTransactionPreview] = None


class SettingsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: AppLanguage
    onboarding_completed: bool


class SettingsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: Optional[AppLanguage] = None
    onboarding_completed: Optional[bool] = None
