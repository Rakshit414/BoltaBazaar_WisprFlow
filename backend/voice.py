"""Voice parsing pipeline: Gemini Flash, Groq, and deterministic local fallback."""

from __future__ import annotations

import json
import os
import re
from typing import Optional

import httpx

from schemas import AppLanguage, LLMExtractionResult, ParserMode
from utils import (
    extract_correction_amounts,
    extract_correction_clause,
    format_inr_from_paise,
    normalize_amount_paise,
    normalize_customer_name,
    rupees_to_paise,
)

SYSTEM_PROMPT = """You extract structured JSON for an Indian shopkeeper's digital khata (Bolta Bazaar).
Return ONLY a JSON object matching these exact keys:
{
  "intent": "CREDIT_GIVEN | PAYMENT_RECEIVED | CASH_SALE | MIXED_TRANSACTION | CORRECTION | UNDO | BALANCE_QUERY | LIST_OUTSTANDING | STOCK_ADD | STOCK_QUERY | REMINDER_DRAFT | DAILY_SUMMARY | UNKNOWN",
  "customer_name": string or null,
  "amount": number or null,
  "cash_received": number or null,
  "credit_added": number or null,
  "transaction_type": "CREDIT_GIVEN | PAYMENT_RECEIVED | CASH_SALE" or null,
  "language_detected": "hi | mr | en | mixed",
  "confidence": number between 0 and 1,
  "needs_clarification": boolean,
  "clarification_question": string or null
}
Rules:
- Never calculate balances or invent missing customer names or amounts.
- If a speaker corrects an amount inline (e.g. '800 nahi 80'), extract the final corrected amount (80).
- For mixed transactions (both credit and payment in one sentence), set intent="MIXED_TRANSACTION", credit_added, and cash_received.
- If confidence is low or required info is missing, set needs_clarification=true and ask one short question in the user's language.
- Do not include any extra properties."""

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_MARATHI_HINTS = (
    "aahe",
    "ahe",
    "dile",
    "ghetle",
    "didshe",
    "adichshe",
    "kaka",
    "tai",
    "आहे",
    "दिले",
    "घेतले",
    "दीडशे",
    "अडीचशे",
)
_ENGLISH_HINTS = (
    "credit",
    "paid",
    "payment",
    "balance",
    "owe",
    "owes",
    "undo",
    "summary",
    "gave",
    "took",
)

_UNDO_RE = re.compile(
    r"\b(undo|hata\s*do|hatado|cancel\s*last|last\s+entry\s+(?:hata|delete|cancel)|pichla.*(?:hata|cancel|mitao|radd)|मागील.*काढा)\b",
    re.IGNORECASE,
)
_CORRECTION_ONLY_RE = re.compile(
    r"^\s*(?:arey\s+)?(?:\d+|[\w\s]+)?\s*(?:nahi|नहीं|ki\s+jagah|badal\s*kar)\b",
    re.IGNORECASE,
)
_TARGETED_CORRECTION_RE = re.compile(
    r"(?:\b\d[\d,]*(?:\.\d{1,2})?\s*(?:rupaye|rs|₹)?\s*(?:ko|ki\s+jagah|se\s+badal\s*kar)\s*\d[\d,]*(?:\.\d{1,2})?\s*(?:rupaye|rs|₹)?\s*(?:kar\s*do|kardo|likho|likh\s*do|the)\b|\bbadal\s*kar\s+\d)",
    re.IGNORECASE,
)
_BALANCE_RE = re.compile(
    r"\b(baaki|baki|balance|hisab|hisaab|kitna\s+hai|kitna\s+baaki|kiti\s+baki|बाकी|किती)\b",
    re.IGNORECASE,
)
_SUMMARY_RE = re.compile(
    r"\b(summary|aaj\s+ka\s+hisab|aaj\s+ka\s+hisaab|today'?s?\s+summary|daily\s+report|aajcha\s+hishob|आज\s+का\s+हिसाब|आजचा\s+हिशोब)\b",
    re.IGNORECASE,
)
_REMINDER_RE = re.compile(
    r"\b(reminder|yaad\s*dila|msg\s+bhej|message\s+bhej|whatsapp)\b",
    re.IGNORECASE,
)
_PAYMENT_RE = re.compile(
    r"\b(diye|diya\s+hai|mila|mile|jama|paid|received|clear\s+kiya|dile|वापस|दिले|जमा|दिए)\b",
    re.IGNORECASE,
)
_CREDIT_RE = re.compile(
    r"\b(udhaar|udhar|khata|credit|likho|likh\s+do|liye|liya|samaan|maal\s+diya|उधार|लिखो|घेतले)\b",
    re.IGNORECASE,
)
_KO_GIVEN_RE = re.compile(r"(?<!\w)(?:ko|को)(?!\w).*?(?<!\w)(?:diye|diya|dile|दिए|दिया|दिले)(?!\w)", re.IGNORECASE)
_CASH_SALE_RE = re.compile(r"\b(cash\s+sale|nakad|nagad|नकद|रोख)\b", re.IGNORECASE)
_CLAUSE_SPLIT_RE = re.compile(r"\b(?:aur|and|lekin|phir|fir)\b", re.IGNORECASE)
_LEADING_PRONOUN_RE = re.compile(
    r"^\s*(?:maine|humne|main|hamne|me|mi|i)\s+",
    re.IGNORECASE,
)
_CUSTOMER_LEAD_RE = re.compile(
    r"^\s*([A-Za-z\u0900-\u097F]+(?:\s+[A-Za-z\u0900-\u097F]+){0,2}?)\s+(?:ko|ne|ka|ki|ke|ने|को|का|की|के|ची|चा)(?!\w)",
    re.IGNORECASE,
)


def detect_language(transcript: str, language_hint: Optional[AppLanguage] = None) -> str:
    lowered = transcript.lower()
    if any(hint in lowered for hint in _MARATHI_HINTS):
        return "mr"
    has_devanagari = bool(_DEVANAGARI_RE.search(transcript))
    has_ascii_words = bool(re.search(r"[a-zA-Z]{2,}", transcript))
    if has_devanagari and has_ascii_words:
        return "mixed"
    if has_devanagari:
        return language_hint if language_hint in {"hi", "mr"} else "hi"
    if any(word in lowered for word in _ENGLISH_HINTS) and not re.search(
        r"\b(ne|ko|ka|udhaar|diye|baaki|rupaye)\b", lowered
    ):
        return "en"
    if language_hint in {"hi", "mr", "en"}:
        return language_hint
    return "hi"


def _clarification_prompt(lang: str, kind: str) -> str:
    prompts = {
        "repeat": {
            "hi": "Phir se boliye, samajh nahi aaya.",
            "mr": "Punha bola, neet samajle nahi.",
            "en": "Please say that again clearly.",
        },
        "amount": {
            "hi": "Kitne rupaye likhne hain? Phir se boliye.",
            "mr": "Kiti rupaye lihayche aahet? Punha bola.",
            "en": "How many rupees was that? Please repeat the amount.",
        },
        "customer": {
            "hi": "Kis grahak ka naam likhna hai?",
            "mr": "Kontya grahakache naav lihayche aahe?",
            "en": "Which customer is this for?",
        },
        "single_entry": {
            "hi": "Ek baar mein ek hi len-den bolein — pehle udhaar ya pehle jama?",
            "mr": "Ekaveli ekach vyavahar bola — aadhi udhar ki aadhi jama?",
            "en": "Please speak one transaction at a time — credit or payment first?",
        },
    }
    bucket = prompts.get(kind, prompts["repeat"])
    if lang == "mr":
        return bucket["mr"]
    if lang == "en":
        return bucket["en"]
    return bucket["hi"]


def _extract_customer_name(transcript: str) -> Optional[str]:
    without_pronoun = _LEADING_PRONOUN_RE.sub("", transcript.strip())
    match = _CUSTOMER_LEAD_RE.match(without_pronoun)
    if not match:
        return None
    raw_name = match.group(1).strip()
    if normalize_customer_name(raw_name) in {
        "",
        "aaj",
        "kal",
        "pichla",
        "ruko",
        "mujhe",
        "hum",
        "maine",
        "humne",
        "last",
    }:
        return None
    return raw_name


def _classify_single_clause(clause: str) -> Optional[str]:
    """Classify a single non-compound clause as CREDIT_GIVEN, PAYMENT_RECEIVED, or CASH_SALE."""
    if _CASH_SALE_RE.search(clause):
        return "CASH_SALE"
    if _CREDIT_RE.search(clause) or (
        _KO_GIVEN_RE.search(clause)
        and not re.search(r"\b(wapas|waapas|return)\b", clause, re.IGNORECASE)
    ):
        return "CREDIT_GIVEN"
    if _PAYMENT_RE.search(clause):
        return "PAYMENT_RECEIVED"
    return None


def parse_mixed_clauses(transcript: str) -> tuple[list[tuple[str, int]], bool]:
    """Parse compound multi-action sentences into [(transaction_type, amount_paise), ...].

    Returns (actions, is_ambiguous). Only unambiguous >=2-action sentences return is_ambiguous=False.
    """
    if re.search(r"\b(?:nahi|नहीं)\b", transcript, re.IGNORECASE):
        return [], False
    if not _CLAUSE_SPLIT_RE.search(transcript):
        return [], False

    raw_parts = [p.strip(" ,.") for p in _CLAUSE_SPLIT_RE.split(transcript) if p.strip(" ,.")]
    if len(raw_parts) < 2:
        return [], False

    actions: list[tuple[str, int]] = []
    for part in raw_parts:
        amt_paise = normalize_amount_paise(part)
        tx_type = _classify_single_clause(part)
        if amt_paise is not None and tx_type is not None:
            actions.append((tx_type, amt_paise))
        elif amt_paise is not None or tx_type is not None:
            # One half of a compound utterance is incomplete/ambiguous -> never save partial!
            return [], True

    if len(actions) >= 2:
        return actions, False
    return [], False


def parse_with_local_fallback(
    transcript: str,
    language_hint: Optional[AppLanguage] = None,
) -> LLMExtractionResult:
    """Deterministic parser for core demo phrases when LLM API keys are absent."""
    cleaned = transcript.strip()
    lang = detect_language(cleaned, language_hint)

    if not cleaned:
        return LLMExtractionResult(
            intent="UNKNOWN",
            language_detected=lang if lang in {"hi", "mr", "en", "mixed"} else "hi",
            confidence=0.0,
            needs_clarification=True,
            clarification_question=_clarification_prompt(lang, "repeat"),
        )

    customer_name = _extract_customer_name(cleaned)

    if _UNDO_RE.search(cleaned):
        return LLMExtractionResult(
            intent="UNDO",
            customer_name=customer_name,
            language_detected=lang,
            confidence=0.9,
            needs_clarification=False,
        )

    if _SUMMARY_RE.search(cleaned):
        return LLMExtractionResult(
            intent="DAILY_SUMMARY",
            language_detected=lang,
            confidence=0.9,
            needs_clarification=False,
        )

    if _REMINDER_RE.search(cleaned):
        if not customer_name:
            return LLMExtractionResult(
                intent="REMINDER_DRAFT",
                language_detected=lang,
                confidence=0.65,
                needs_clarification=True,
                clarification_question=_clarification_prompt(lang, "customer"),
            )
        return LLMExtractionResult(
            intent="REMINDER_DRAFT",
            customer_name=customer_name,
            language_detected=lang,
            confidence=0.9,
            needs_clarification=False,
        )

    # Compound / mixed multi-transaction utterances
    mixed_actions, mixed_ambiguous = parse_mixed_clauses(cleaned)
    if mixed_ambiguous:
        return LLMExtractionResult(
            intent="MIXED_TRANSACTION",
            customer_name=customer_name,
            language_detected=lang,
            confidence=0.5,
            needs_clarification=True,
            clarification_question=_clarification_prompt(lang, "single_entry"),
        )
    if mixed_actions:
        if not customer_name:
            return LLMExtractionResult(
                intent="MIXED_TRANSACTION",
                language_detected=lang,
                confidence=0.55,
                needs_clarification=True,
                clarification_question=_clarification_prompt(lang, "customer"),
            )
        credit_total_paise = sum(amt for t, amt in mixed_actions if t == "CREDIT_GIVEN")
        payment_total_paise = sum(amt for t, amt in mixed_actions if t == "PAYMENT_RECEIVED")
        return LLMExtractionResult(
            intent="MIXED_TRANSACTION",
            customer_name=customer_name,
            credit_added=(credit_total_paise / 100) if credit_total_paise else None,
            cash_received=(payment_total_paise / 100) if payment_total_paise else None,
            language_detected=lang,
            confidence=0.9,
            needs_clarification=False,
        )

    # Targeted correction ("Sharma ji ke 500 ko 50 kar do.") or pure inline correction ("500 nahi, 50 rupaye the.")
    if _TARGETED_CORRECTION_RE.search(cleaned) or (
        _CORRECTION_ONLY_RE.match(cleaned) and not customer_name
    ):
        _, new_paise = extract_correction_amounts(cleaned)
        if new_paise is not None and new_paise > 0:
            return LLMExtractionResult(
                intent="CORRECTION",
                customer_name=customer_name,
                amount=new_paise / 100,
                language_detected=lang,
                confidence=0.88,
                needs_clarification=False,
            )

    amount_paise = normalize_amount_paise(cleaned)
    amount_rupees = (amount_paise / 100) if amount_paise is not None else None

    if _BALANCE_RE.search(cleaned) and amount_paise is None:
        if not customer_name:
            return LLMExtractionResult(
                intent="BALANCE_QUERY",
                language_detected=lang,
                confidence=0.65,
                needs_clarification=True,
                clarification_question=_clarification_prompt(lang, "customer"),
            )
        return LLMExtractionResult(
            intent="BALANCE_QUERY",
            customer_name=customer_name,
            language_detected=lang,
            confidence=0.9,
            needs_clarification=False,
        )

    # Determine transaction type from explicit cues (never guess!)
    if _CASH_SALE_RE.search(cleaned):
        tx_type = "CASH_SALE"
        intent = "CASH_SALE"
    elif _CREDIT_RE.search(cleaned) or (
        _KO_GIVEN_RE.search(cleaned) and not re.search(r"\b(wapas|waapas|return)\b", cleaned, re.IGNORECASE)
    ):
        tx_type = "CREDIT_GIVEN"
        intent = "CREDIT_GIVEN"
    elif _PAYMENT_RE.search(cleaned):
        tx_type = "PAYMENT_RECEIVED"
        intent = "PAYMENT_RECEIVED"
    else:
        return LLMExtractionResult(
            intent="UNKNOWN",
            customer_name=customer_name,
            amount=amount_rupees,
            language_detected=lang,
            confidence=0.3,
            needs_clarification=True,
            clarification_question=_clarification_prompt(lang, "repeat"),
        )

    if amount_rupees is None:
        return LLMExtractionResult(
            intent=intent,
            customer_name=customer_name,
            transaction_type=tx_type,
            language_detected=lang,
            confidence=0.55,
            needs_clarification=True,
            clarification_question=_clarification_prompt(lang, "amount"),
        )

    if tx_type != "CASH_SALE" and not customer_name:
        return LLMExtractionResult(
            intent=intent,
            amount=amount_rupees,
            transaction_type=tx_type,
            language_detected=lang,
            confidence=0.55,
            needs_clarification=True,
            clarification_question=_clarification_prompt(lang, "customer"),
        )

    return LLMExtractionResult(
        intent=intent,
        customer_name=customer_name,
        amount=amount_rupees,
        transaction_type=tx_type,
        language_detected=lang,
        confidence=0.9,
        needs_clarification=False,
    )


async def _call_gemini(transcript: str, api_key: str, model: str) -> LLMExtractionResult:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": transcript}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.post(url, params={"key": api_key}, json=payload)
        resp.raise_for_status()
        data = resp.json()
    raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
    return LLMExtractionResult.model_validate(json.loads(raw_text))


async def _call_groq(transcript: str, api_key: str, model: str) -> LLMExtractionResult:
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}"}
    payload = {
        "model": model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": transcript},
        ],
    }
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
    raw_text = data["choices"][0]["message"]["content"]
    return LLMExtractionResult.model_validate(json.loads(raw_text))


async def parse_voice_transcript(
    transcript: str,
    language_hint: Optional[AppLanguage] = None,
) -> tuple[LLMExtractionResult, ParserMode]:
    """Select configured LLM provider or transparently fall back to local deterministic parser."""
    provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    model = os.getenv("LLM_MODEL", "").strip()

    if provider == "gemini" and gemini_key:
        try:
            result = await _call_gemini(transcript, gemini_key, model or "gemini-2.5-flash")
            return result, "gemini"
        except Exception:
            pass
    elif provider == "groq" and groq_key:
        try:
            result = await _call_groq(transcript, groq_key, model or "llama-3.3-70b-versatile")
            return result, "groq"
        except Exception:
            pass

    return parse_with_local_fallback(transcript, language_hint), "local_fallback"


def build_readback_text(extraction: LLMExtractionResult, amount_paise: Optional[int]) -> str:
    """Build concise spoken confirmation text in the detected language."""
    if extraction.needs_clarification and extraction.clarification_question:
        return extraction.clarification_question

    amount_label = format_inr_from_paise(amount_paise) if amount_paise is not None else ""
    name = extraction.customer_name or ""

    if extraction.intent == "CREDIT_GIVEN" and amount_paise is not None:
        if extraction.language_detected == "en":
            return f"{name}, {amount_label} credit. Is this right?"
        if extraction.language_detected == "mr":
            return f"{name}, {amount_label} udhar. Barobar aahe ka?"
        return f"{name}, {amount_label} udhaar. Sahi hai?"

    if extraction.intent == "PAYMENT_RECEIVED" and amount_paise is not None:
        if extraction.language_detected == "en":
            return f"{name}, {amount_label} payment received. Is this right?"
        if extraction.language_detected == "mr":
            return f"{name}, {amount_label} jama. Barobar aahe ka?"
        return f"{name}, {amount_label} jama. Sahi hai?"

    if extraction.intent == "CASH_SALE" and amount_paise is not None:
        if extraction.language_detected == "en":
            return f"Cash sale of {amount_label}. Is this right?"
        if extraction.language_detected == "mr":
            return f"{amount_label} rokh vikri. Barobar aahe ka?"
        return f"{amount_label} nakad bikri. Sahi hai?"

    if extraction.intent == "MIXED_TRANSACTION":
        parts = []
        if extraction.credit_added:
            c_label = format_inr_from_paise(rupees_to_paise(extraction.credit_added))
            if extraction.language_detected == "en":
                parts.append(f"{c_label} credit")
            elif extraction.language_detected == "mr":
                parts.append(f"{c_label} udhar")
            else:
                parts.append(f"{c_label} udhaar")
        if extraction.cash_received:
            p_label = format_inr_from_paise(rupees_to_paise(extraction.cash_received))
            if extraction.language_detected == "en":
                parts.append(f"{p_label} payment received")
            else:
                parts.append(f"{p_label} jama")
        joined = " and ".join(parts) if extraction.language_detected == "en" else " aur ".join(parts)
        if extraction.language_detected == "en":
            return f"{name}: {joined}. Is this right?"
        if extraction.language_detected == "mr":
            return f"{name}: {' aani '.join(parts)}. Barobar aahe ka?"
        return f"{name}: {joined}. Sahi hai?"

    if extraction.intent == "UNDO":
        prefix = f"{name} ki " if name else ""
        if extraction.language_detected == "en":
            return (
                f"Remove {name}'s last transaction. Is this right?"
                if name
                else "Remove the last transaction. Is this right?"
            )
        if extraction.language_detected == "mr":
            return (
                f"{name} yanchi magil nond radda karaychi aahe. Barobar aahe ka?"
                if name
                else "Magil nond radda karaychi aahe. Barobar aahe ka?"
            )
        return f"{prefix}pichla transaction hatana hai. Sahi hai?".capitalize() if not prefix else f"{name} ka pichla transaction hatana hai. Sahi hai?"

    if extraction.intent == "CORRECTION" and amount_paise is not None:
        if extraction.language_detected == "en":
            return (
                f"Update {name}'s entry to {amount_label}. Is this right?"
                if name
                else f"Update last entry to {amount_label}. Is this right?"
            )
        if extraction.language_detected == "mr":
            return (
                f"{name} chi nond badlun {amount_label} karaychi. Barobar aahe ka?"
                if name
                else f"Magil nond badlun {amount_label} karaychi. Barobar aahe ka?"
            )
        return (
            f"{name} ki entry badal kar {amount_label} karna hai. Sahi hai?"
            if name
            else f"Naya amount {amount_label} karna hai. Sahi hai?"
        )

    if extraction.intent == "BALANCE_QUERY" and name:
        return f"{name} ka hisaab dekh rahe hain."

    if extraction.intent == "DAILY_SUMMARY":
        if extraction.language_detected == "en":
            return "Checking today's summary."
        if extraction.language_detected == "mr":
            return "Aajcha hishob pahat aahe."
        return "Aaj ka hisaab dekh rahe hain."

    return _clarification_prompt(extraction.language_detected, "repeat")


def build_disambiguation_readback(spoken_name: str, candidate_names: list[str], lang: str) -> str:
    joined = " ya ".join(candidate_names[:3])
    if lang == "en":
        return f"Which {spoken_name}? {joined}?"
    if lang == "mr":
        return f"Konte {spoken_name}? {joined}?"
    return f"Kaunse {spoken_name}? {joined}?"


def build_target_disambiguation_readback(lang: str) -> str:
    if lang == "en":
        return "Multiple matching entries found. Please select the exact transaction."
    if lang == "mr":
        return "Ekahun adhik nondi sapadlya. Yogya nond nivda."
    return "Ek se zyada entries mili hain. Sahi transaction chunein."


def build_balance_readback(customer_name: str, balance_paise: int, lang: str) -> str:
    formatted = format_inr_from_paise(balance_paise)
    if lang == "en":
        return f"{customer_name}'s outstanding balance is {formatted}."
    if lang == "mr":
        return f"{customer_name} yanchi baki {formatted} aahe."
    if balance_paise == 0:
        return f"{customer_name} ka koi baaki nahi hai."
    return f"{customer_name} ka {formatted} baaki hai."
