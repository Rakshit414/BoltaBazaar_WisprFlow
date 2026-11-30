import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from main import app
from schemas import ConfirmTransactionRequest, LLMExtractionResult
from voice import parse_with_local_fallback


def test_strict_schema_rejects_unexpected_and_invalid_fields():
    valid = LLMExtractionResult(
        intent="CREDIT_GIVEN",
        customer_name="Sharma ji",
        amount=500,
        transaction_type="CREDIT_GIVEN",
        language_detected="hi",
        confidence=0.92,
        needs_clarification=False,
    )
    assert valid.intent == "CREDIT_GIVEN"

    with pytest.raises(ValidationError):
        LLMExtractionResult(
            intent="CREDIT_GIVEN",
            customer_name="Sharma",
            amount=500,
            confidence=0.9,
            unexpected_field="reject_me",
        )

    with pytest.raises(ValidationError):
        LLMExtractionResult(
            intent="INVALID_INTENT",
            confidence=0.9,
        )

    with pytest.raises(ValidationError):
        LLMExtractionResult(
            intent="CREDIT_GIVEN",
            amount=-10,
            confidence=0.9,
        )

    with pytest.raises(ValidationError):
        LLMExtractionResult(
            intent="CREDIT_GIVEN",
            confidence=1.5,
        )


def test_confirm_schema_rejects_client_calculated_balance_or_paise():
    with pytest.raises(ValidationError):
        ConfirmTransactionRequest(
            intent="CREDIT_GIVEN",
            raw_transcript="Sharma ji ne 500 udhaar liye.",
            customer_name="Sharma ji",
            amount_paise=99900,
        )

    with pytest.raises(ValidationError):
        ConfirmTransactionRequest(
            intent="CREDIT_GIVEN",
            raw_transcript="Sharma ji ne 500 udhaar liye.",
            customer_name="Sharma ji",
            balance_paise=100,
        )


def test_local_fallback_parses_core_phrases_and_flags_unclear():
    credit = parse_with_local_fallback("Sharma ji ne 500 udhaar liye.")
    assert credit.intent == "CREDIT_GIVEN"
    assert credit.customer_name == "Sharma ji"
    assert credit.amount == 500.0
    assert credit.needs_clarification is False

    payment = parse_with_local_fallback("Gupta ji ne 300 rupaye diye.")
    assert payment.intent == "PAYMENT_RECEIVED"
    assert payment.customer_name == "Gupta ji"
    assert payment.amount == 300.0
    assert payment.needs_clarification is False

    cash_sale = parse_with_local_fallback("500 rupaye cash sale")
    assert cash_sale.intent == "CASH_SALE"
    assert cash_sale.amount == 500.0
    assert cash_sale.needs_clarification is False

    balance = parse_with_local_fallback("Sharma ji ka kitna baaki hai?")
    assert balance.intent == "BALANCE_QUERY"
    assert balance.customer_name == "Sharma ji"
    assert balance.needs_clarification is False

    correction = parse_with_local_fallback("500 nahi, 50 rupaye the.")
    assert correction.intent == "CORRECTION"
    assert correction.amount == 50.0
    assert correction.needs_clarification is False

    undo = parse_with_local_fallback("Ruko, pichla transaction hata do.")
    assert undo.intent == "UNDO"
    assert undo.needs_clarification is False

    unclear = parse_with_local_fallback("hello something random")
    assert unclear.intent == "UNKNOWN"
    assert unclear.needs_clarification is True
    assert unclear.clarification_question is not None


def test_eight_review_phrases_safety_and_non_mutation(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    client = TestClient(app)

    cases = [
        ("Sharma ji ne 500 rupaye udhaar liye.", "CREDIT_GIVEN", "Sharma ji", 50000, "CREDIT_GIVEN", False),
        ("Gupta ji ne 300 rupaye diye.", "PAYMENT_RECEIVED", "Gupta ji", 30000, "PAYMENT_RECEIVED", False),
        ("Verma ji ko derh sau ka samaan udhaar diya.", "CREDIT_GIVEN", "Verma ji", 15000, "CREDIT_GIVEN", False),
        ("Sharma ji ka kitna baaki hai?", "BALANCE_QUERY", "Sharma ji", None, None, False),
        ("500 nahi, 50 rupaye the.", "CORRECTION", None, 5000, None, False),
        ("Ruko, pichla transaction hata do.", "UNDO", None, None, None, False),
        ("Ramesh Sharma ko 200 diye.", "CREDIT_GIVEN", "Ramesh Sharma", 20000, "CREDIT_GIVEN", False),
        ("वेद को 500 रुपए दिए", "CREDIT_GIVEN", "वेद", 50000, "CREDIT_GIVEN", False),
        ("वेद को 500 रुपए दिए वेद", "CREDIT_GIVEN", "वेद", 50000, "CREDIT_GIVEN", False),
        ("Maine Gupta ji ko 500 ka maal diya aur unhone 200 diye.", "MIXED_TRANSACTION", "Gupta ji", None, None, False),
    ]

    for transcript, exp_intent, exp_cust, exp_paise, exp_tx_type, exp_clarify in cases:
        res = client.post("/api/voice/parse", json={"transcript": transcript})
        assert res.status_code == 200
        body = res.json()
        assert body["db_mutated"] is False
        assert body["extraction"]["intent"] == exp_intent
        assert body["extraction"]["customer_name"] == exp_cust
        assert body["amount_paise"] == exp_paise
        assert body["extraction"]["transaction_type"] == exp_tx_type
        assert body["extraction"]["needs_clarification"] is exp_clarify

    mixed = client.post(
        "/api/voice/parse",
        json={"transcript": "Maine Gupta ji ko 500 ka maal diya aur unhone 200 diye."},
    ).json()
    assert mixed["requires_confirmation"] is True
    assert [(a["transaction_type"], a["amount_paise"]) for a in mixed["mixed_actions"]] == [
        ("CREDIT_GIVEN", 50000),
        ("PAYMENT_RECEIVED", 20000),
    ]

    ambig_mixed = client.post(
        "/api/voice/parse",
        json={"transcript": "Maine Gupta ji ko 500 ka maal diya aur unhone kuch diye."},
    ).json()
    assert ambig_mixed["extraction"]["intent"] == "MIXED_TRANSACTION"
    assert ambig_mixed["extraction"]["needs_clarification"] is True
    assert ambig_mixed["requires_confirmation"] is False
    assert ambig_mixed["mixed_actions"] == []

    targeted_corr = client.post("/api/voice/parse", json={"transcript": "Sharma ji ke 500 ko 50 kar do."}).json()
    assert targeted_corr["extraction"]["intent"] == "CORRECTION"
    assert targeted_corr["extraction"]["customer_name"] == "Sharma ji"
    assert targeted_corr["amount_paise"] == 5000

    scoped_undo = client.post("/api/voice/parse", json={"transcript": "Gupta ji ki last entry hata do."}).json()
    assert scoped_undo["extraction"]["intent"] == "UNDO"
    assert scoped_undo["extraction"]["customer_name"] == "Gupta ji"


def test_api_health_settings_and_readonly_parse_without_env(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["parser_mode"] == "local_fallback"

    settings = client.get("/api/settings")
    assert settings.status_code == 200
    assert settings.json()["language"] in {"hi", "mr", "en"}

    parsed = client.post(
        "/api/voice/parse",
        json={"transcript": "Verma ji ko derh sau ka samaan udhaar diya."},
    )
    assert parsed.status_code == 200
    body = parsed.json()
    assert body["parser_mode"] == "local_fallback"
    assert body["amount_paise"] == 15000
    assert body["formatted_amount"] == "₹150"
    assert body["normalized_customer_name"] == "verma"
    assert body["requires_confirmation"] is True
    assert body["db_mutated"] is False


def test_confirm_returns_localized_503_when_db_unavailable(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    client = TestClient(app)
    res = client.post(
        "/api/transactions/confirm",
        json={
            "intent": "CREDIT_GIVEN",
            "raw_transcript": "Sharma ji ne 500 udhaar liye.",
            "customer_name": "Sharma ji",
            "amount": 500,
            "language": "hi",
        },
    )
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "db_unavailable"
