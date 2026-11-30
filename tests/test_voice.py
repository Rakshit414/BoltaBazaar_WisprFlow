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


def test_complete_multilingual_voice_parsing_suite(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    client = TestClient(app)

    cases = [
        ("वेद को पाँच सौ रुपए दिए", "CREDIT_GIVEN", "वेद", 50000),
        ("Veda ko 500 rupaye diye", "CREDIT_GIVEN", "Veda", 50000),
        ("Ved ko 500 diye", "CREDIT_GIVEN", "Ved", 50000),
        ("500 rupees given to Veda", "CREDIT_GIVEN", "Veda", 50000),
        ("I gave Veda 500 rupees", "CREDIT_GIVEN", "Veda", 50000),
        ("Veda ne 500 rupaye udhaar liye", "CREDIT_GIVEN", "Veda", 50000),
        ("Gupta ji ne 300 rupaye diye", "PAYMENT_RECEIVED", "Gupta ji", 30000),
        ("Veda paid 500 rupees", "PAYMENT_RECEIVED", "Veda", 50000),
        ("Received 500 from Veda", "PAYMENT_RECEIVED", "Veda", 50000),
        ("Veda ne 500 pay kiye", "PAYMENT_RECEIVED", "Veda", 50000),
        ("500 rupaye cash sale", "CASH_SALE", None, 50000),
        ("Veda ka balance batao", "BALANCE_QUERY", "Veda", None),
        ("Veda ka kitna baaki hai", "BALANCE_QUERY", "Veda", None),
        ("Aaj ka hisaab batao", "DAILY_SUMMARY", None, None),
        ("Ruko, pichla transaction hata do", "UNDO", None, None),
        ("Veda ke 500 ko 50 kar do", "CORRECTION", "Veda", 5000),
        ("वेद ला पाचशे रुपये दिले", "CREDIT_GIVEN", "वेद", 50000),
        ("Ramesh Sharma ko ₹200 diye", "CREDIT_GIVEN", "Ramesh Sharma", 20000),
    ]

    for transcript, exp_intent, exp_cust, exp_paise in cases:
        res = client.post("/api/voice/parse", json={"transcript": transcript})
        assert res.status_code == 200, transcript
        body = res.json()
        assert body["db_mutated"] is False
        assert body["extraction"]["needs_clarification"] is False, transcript
        assert body["extraction"]["intent"] == exp_intent, transcript
        assert body["extraction"]["customer_name"] == exp_cust, transcript
        assert body["amount_paise"] == exp_paise, transcript


def test_multiturn_customer_and_amount_clarification_flows(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    client = TestClient(app)

    # English: "500 rupees given." -> "Veda."
    en_1 = client.post("/api/voice/parse", json={"transcript": "500 rupees given."}).json()
    assert en_1["extraction"]["intent"] == "CREDIT_GIVEN"
    assert en_1["extraction"]["needs_clarification"] is True
    assert en_1["pending_clarification"]["missing_field"] == "customer"
    assert en_1["pending_clarification"]["pending_amount_paise"] == 50000

    en_2 = client.post(
        "/api/voice/parse",
        json={"transcript": "Veda.", "clarification_context": en_1["pending_clarification"]},
    ).json()
    assert en_2["extraction"]["intent"] == "CREDIT_GIVEN"
    assert en_2["extraction"]["customer_name"] == "Veda"
    assert en_2["amount_paise"] == 50000
    assert en_2["requires_confirmation"] is True
    assert en_2["db_mutated"] is False

    # Hindi: "500 रुपये दिए" -> "वेद"
    hi_1 = client.post("/api/voice/parse", json={"transcript": "500 रुपये दिए"}).json()
    assert hi_1["pending_clarification"]["missing_field"] == "customer"
    hi_2 = client.post(
        "/api/voice/parse",
        json={"transcript": "वेद", "clarification_context": hi_1["pending_clarification"]},
    ).json()
    assert hi_2["extraction"]["intent"] == "CREDIT_GIVEN"
    assert hi_2["extraction"]["customer_name"] == "वेद"
    assert hi_2["amount_paise"] == 50000
    assert hi_2["requires_confirmation"] is True

    # Marathi: "पाचशे रुपये दिले" -> "वेद"
    mr_1 = client.post("/api/voice/parse", json={"transcript": "पाचशे रुपये दिले"}).json()
    assert mr_1["pending_clarification"]["missing_field"] == "customer"
    mr_2 = client.post(
        "/api/voice/parse",
        json={"transcript": "वेद", "clarification_context": mr_1["pending_clarification"]},
    ).json()
    assert mr_2["extraction"]["intent"] == "CREDIT_GIVEN"
    assert mr_2["extraction"]["customer_name"] == "वेद"
    assert mr_2["amount_paise"] == 50000

    # Missing amount clarification: "Veda ko udhaar diya" -> "500"
    amt_1 = client.post("/api/voice/parse", json={"transcript": "Veda ko udhaar diya"}).json()
    assert amt_1["pending_clarification"]["missing_field"] == "amount"
    amt_2 = client.post(
        "/api/voice/parse",
        json={"transcript": "500", "clarification_context": amt_1["pending_clarification"]},
    ).json()
    assert amt_2["extraction"]["intent"] == "CREDIT_GIVEN"
    assert amt_2["extraction"]["customer_name"] == "Veda"
    assert amt_2["amount_paise"] == 50000
    assert amt_2["requires_confirmation"] is True

    # Negative/zero amount should ask for clarification, never guess
    neg = client.post("/api/voice/parse", json={"transcript": "Veda ko -500 udhaar diya"}).json()
    assert neg["extraction"]["needs_clarification"] is True
    assert neg["amount_paise"] is None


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


def test_ambiguous_direction_clarification_and_natural_phrasings(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    client = TestClient(app)

    # 1. Ambiguous phrase must NEVER guess direction, must preserve customer + amount and ask direction
    amb = client.post("/api/voice/parse", json={"transcript": "250 rupees to Ramesh"}).json()
    assert amb["extraction"]["intent"] == "UNKNOWN"
    assert amb["extraction"]["customer_name"] == "Ramesh"
    assert amb["amount_paise"] == 25000
    assert amb["clarification_reason"] == "ambiguous_direction"
    assert amb["pending_clarification"]["missing_field"] == "direction"
    assert amb["pending_clarification"]["pending_customer_name"] == "Ramesh"
    assert amb["pending_clarification"]["pending_amount_paise"] == 25000
    assert amb["readback_text"] == "Did you give ₹250 to Ramesh, or did Ramesh pay you ₹250?"
    assert amb["requires_confirmation"] is False
    assert amb["db_mutated"] is False

    # 2. All six natural direction clarification replies must preserve customer & amount
    for reply, expected_intent in [
        ("I gave him", "CREDIT_GIVEN"),
        ("Udhar diya", "CREDIT_GIVEN"),
        ("Maine diye", "CREDIT_GIVEN"),
        ("He paid me", "PAYMENT_RECEIVED"),
        ("Usne diye", "PAYMENT_RECEIVED"),
        ("Payment mila", "PAYMENT_RECEIVED"),
    ]:
        res = client.post(
            "/api/voice/parse",
            json={"transcript": reply, "clarification_context": amb["pending_clarification"]},
        ).json()
        assert res["extraction"]["intent"] == expected_intent
        assert res["extraction"]["transaction_type"] == expected_intent
        assert res["extraction"]["customer_name"] == "Ramesh"
        assert res["amount_paise"] == 25000
        assert res["requires_confirmation"] is True
        assert res["pending_clarification"] is None

    # 3. Invalid reply to direction prompt keeps context and re-asks direction
    bad_reply = client.post(
        "/api/voice/parse",
        json={"transcript": "Hello", "clarification_context": amb["pending_clarification"]},
    ).json()
    assert bad_reply["clarification_reason"] == "ambiguous_direction"
    assert bad_reply["pending_clarification"]["missing_field"] == "direction"
    assert bad_reply["pending_clarification"]["pending_customer_name"] == "Ramesh"
    assert bad_reply["pending_clarification"]["pending_amount_paise"] == 25000

    # 4. Natural English and Hinglish phrasing matrix
    for phrase, expected_intent in [
        ("I gave 250 to Ramesh", "CREDIT_GIVEN"),
        ("Ramesh paid me 250", "PAYMENT_RECEIVED"),
        ("Ramesh ko 250 diye", "CREDIT_GIVEN"),
        ("Ramesh se 250 mile", "PAYMENT_RECEIVED"),
        ("250 udhaar Ramesh ko", "CREDIT_GIVEN"),
        ("Ramesh ka 250 baaki hai", "CREDIT_GIVEN"),
    ]:
        parsed = client.post("/api/voice/parse", json={"transcript": phrase}).json()
        assert parsed["extraction"]["intent"] == expected_intent, f"Failed on {phrase}: {parsed}"
        assert parsed["extraction"]["customer_name"] == "Ramesh", f"Customer wrong on {phrase}: {parsed}"
        assert parsed["amount_paise"] == 25000, f"Amount wrong on {phrase}: {parsed}"
        assert parsed["requires_confirmation"] is True


def test_five_clarification_categories_distinguished(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    client = TestClient(app)

    amb = client.post("/api/voice/parse", json={"transcript": "250 rupees to Ramesh"}).json()
    assert amb["clarification_reason"] == "ambiguous_direction"

    missing_cust = client.post("/api/voice/parse", json={"transcript": "500 rupees given"}).json()
    assert missing_cust["clarification_reason"] == "missing_customer"
    assert missing_cust["pending_clarification"]["missing_field"] == "customer"

    missing_amt = client.post("/api/voice/parse", json={"transcript": "Ramesh ko udhaar diya"}).json()
    assert missing_amt["clarification_reason"] == "missing_amount"
    assert missing_amt["pending_clarification"]["missing_field"] == "amount"

    inc = client.post("/api/voice/parse", json={"transcript": "250"}).json()
    assert inc["clarification_reason"] == "incomplete_sentence"
    assert inc["amount_paise"] == 25000
    assert inc["pending_clarification"] is None

    unrec = client.post("/api/voice/parse", json={"transcript": "hmm hello"}).json()
    assert unrec["clarification_reason"] == "unrecognized_speech"
    assert unrec["pending_clarification"] is None
