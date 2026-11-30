"""Voice parsing pipeline: Gemini Flash, Groq, and deterministic local fallback."""

from __future__ import annotations

import json
import os
import re
from typing import Optional

import httpx

from schemas import (
    AppLanguage,
    ClarificationContext,
    ClarificationReason,
    LLMExtractionResult,
    ParserMode,
)
from utils import (
    WB_L,
    WB_R,
    extract_correction_amounts,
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
- Never guess transaction direction when ambiguous (e.g. '250 rupees to Ramesh'); set needs_clarification=true and ask whether credit was given or payment was received.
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
    "पाचशे",
    "शंभर",
    "दोनशे",
    "रुपये दिले",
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
    "given",
    "received",
    "rupees",
    "from",
    "to",
)

_UNDO_RE = re.compile(
    rf"{WB_L}(?:undo|hata\s*do|hatado|cancel\s*last|last\s+entry\s+(?:hata|delete|cancel)|pichla.*(?:hata|cancel|mitao|radd)|मागील.*काढा|पिछला.*हटा){WB_R}",
    re.IGNORECASE,
)
_CORRECTION_ONLY_RE = re.compile(
    rf"^\s*(?:arey\s+)?(?:\d+|[\w\u0900-\u097F\s]+)?\s*(?:nahi|नहीं|ki\s+jagah|badal\s*kar){WB_R}",
    re.IGNORECASE,
)
_TARGETED_CORRECTION_RE = re.compile(
    rf"(?:{WB_L}\d[\d,]*(?:\.\d{{1,2}})?\s*(?:rupaye|rupees|rs|₹|रुपए|रुपये)?\s*(?:ko|को|ki\s+jagah|se\s+badal\s*kar)\s*\d[\d,]*(?:\.\d{{1,2}})?\s*(?:rupaye|rupees|rs|₹|रुपए|रुपये)?\s*(?:kar\s*do|kardo|likho|likh\s*do|the|कर\s*दो){WB_R}|{WB_L}badal\s*kar\s+\d)",
    re.IGNORECASE,
)
_BALANCE_QUERY_CUE_RE = re.compile(
    rf"{WB_L}(?:kitna|kiti|kya|batao|bata|check|show|balance|hisab|hisaab|कितना|किती|बताओ|हिसाब){WB_R}",
    re.IGNORECASE,
)
_BAAKI_RE = re.compile(
    rf"{WB_L}(?:baaki|baki|बाकी){WB_R}",
    re.IGNORECASE,
)
_SUMMARY_RE = re.compile(
    rf"{WB_L}(?:summary|aaj\s+ka\s+hisab|aaj\s+ka\s+hisaab|today'?s?\s+summary|daily\s+report|aajcha\s+hishob|आज\s+का\s+हिसाब|आजचा\s+हिशोब){WB_R}",
    re.IGNORECASE,
)
_REMINDER_RE = re.compile(
    rf"{WB_L}(?:reminder|yaad\s*dila|msg\s+bhej|message\s+bhej|whatsapp){WB_R}",
    re.IGNORECASE,
)
_CASH_SALE_RE = re.compile(
    rf"{WB_L}(?:cash\s+sale|nakad|nagad|नकद|रोख){WB_R}",
    re.IGNORECASE,
)

# Direction cues (evaluated with Devanagari-safe boundaries!)
_EXPLICIT_CREDIT_RE = re.compile(
    rf"{WB_L}(?:udhaar|udhar|khata|credit|likho|likh\s*do|liye|liya|samaan|maal\s+diya|gave|given|lent|owes|owe|took|उधार|लिखो|लिख\s*दो|लिए|लिया|सामान|माल\s+दिया|घेतले|घेतला){WB_R}",
    re.IGNORECASE,
)
_KO_GIVEN_RE = re.compile(
    rf"{WB_L}(?:ko|la|को|ला){WB_R}.*{WB_L}(?:diye|diya|dile|दिए|दिया|दिले){WB_R}",
    re.IGNORECASE,
)
_BARE_GIVEN_VERB_RE = re.compile(
    rf"{WB_L}(?:diye|diya|dile|दिए|दिया|दिले){WB_R}",
    re.IGNORECASE,
)
_CUSTOMER_NE_RE = re.compile(
    rf"{WB_L}(?:ne|unhone|usne|inhone|ने|उन्होंने|उसने){WB_R}",
    re.IGNORECASE,
)
_EXPLICIT_PAYMENT_RE = re.compile(
    rf"{WB_L}(?:paid|pay\s+kiye|pay\s+kiya|pay\s+kar|received|mila|mile|jama|clear\s+kiya|वापस|जमा|मिले|मिला|दिए\s+हैं){WB_R}",
    re.IGNORECASE,
)

_CLAUSE_SPLIT_RE = re.compile(rf"{WB_L}(?:aur|and|lekin|phir|fir|और){WB_R}", re.IGNORECASE)
_LEADING_PRONOUN_RE = re.compile(
    rf"^\s*(?:maine|humne|main|hamne|me|mi|i|we|मैंने|हमने|मैं|मी)\s+",
    re.IGNORECASE,
)

# Customer extraction patterns across word orders (front, middle, and trailing)
_POSTPOSITION_NAME_RE = re.compile(
    rf"^\s*([A-Za-z\u0900-\u097F]+(?:\s+[A-Za-z\u0900-\u097F]+){{0,2}}?)\s+(?:ko|ne|ka|ki|ke|la|se|को|ने|का|की|के|ला|चे|ची|चा|से){WB_R}",
    re.IGNORECASE,
)
_ANYWHERE_POSTPOSITION_NAME_RE = re.compile(
    rf"{WB_L}([A-Za-z\u0900-\u097F]+)\s+(?:ko|ne|la|se|को|ने|ला|से){WB_R}",
    re.IGNORECASE,
)
_GIVEN_TO_NAME_RE = re.compile(
    rf"{WB_L}(?:given\s+to|gave\s+to|paid\s+to|credit\s+to|rupees\s+to|rupaye\s+to|rs\s+to|to)\s+([A-Za-z\u0900-\u097F]+(?:\s+[A-Za-z\u0900-\u097F]+){{0,2}}?)(?:\s|$|[.,!?])",
    re.IGNORECASE,
)
_RECEIVED_FROM_NAME_RE = re.compile(
    rf"{WB_L}(?:from)\s+([A-Za-z\u0900-\u097F]+(?:\s+[A-Za-z\u0900-\u097F]+){{0,2}}?)(?:\s|$|[.,!?])",
    re.IGNORECASE,
)
_GAVE_INLINE_NAME_RE = re.compile(
    rf"{WB_L}(?:gave|lent)\s+([A-Za-z\u0900-\u097F]+(?:\s+[A-Za-z\u0900-\u097F]+){{0,2}}?)\s+(?:\d|₹|rs|rupees|rupaye)",
    re.IGNORECASE,
)
_EN_SUBJECT_VERB_NAME_RE = re.compile(
    rf"^\s*([A-Za-z\u0900-\u097F]+(?:\s+[A-Za-z\u0900-\u097F]+){{0,2}}?)\s+(?:paid|gave|took|owes|owed|received){WB_R}",
    re.IGNORECASE,
)

_NON_NAME_WORDS = {
    "",
    "aaj",
    "kal",
    "pichla",
    "ruko",
    "mujhe",
    "hum",
    "maine",
    "humne",
    "unhone",
    "usne",
    "last",
    "i",
    "we",
    "you",
    "me",
    "him",
    "her",
    "rupees",
    "rupaye",
    "rs",
    "cash",
    "credit",
    "udhaar",
    "udhar",
    "payment",
    "paid",
    "pay",
    "given",
    "gave",
    "received",
    "from",
    "to",
    "baaki",
    "baki",
    "hai",
    "diye",
    "diya",
    "mile",
    "mila",
    "haan",
    "ha",
    "nahi",
    "na",
    "yes",
    "no",
    "cancel",
    "रुपए",
    "रुपये",
    "उधार",
    "नकद",
    "आज",
    "कल",
}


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
        rf"{WB_L}(?:ne|ko|ka|ki|ke|udhaar|udhar|diye|diya|baaki|rupaye|kiya|kiye){WB_R}",
        lowered,
    ):
        return "en"
    if language_hint in {"hi", "mr", "en"}:
        return language_hint
    return "hi"


def _clarification_prompt(
    lang: str,
    kind: str,
    customer_name: Optional[str] = None,
    amount_paise: Optional[int] = None,
) -> str:
    amt_str = format_inr_from_paise(amount_paise) if amount_paise else ""
    cust_str = customer_name or ""

    if kind == "direction" and cust_str and amt_str:
        if lang == "en":
            return f"Did you give {amt_str} to {cust_str}, or did {cust_str} pay you {amt_str}?"
        if lang == "mr":
            return f"Tumhi {cust_str} la {amt_str} udhar dile, ki {cust_str} ne {amt_str} jama kele?"
        return f"Kya aapne {cust_str} ko {amt_str} udhaar diye, ya {cust_str} ne {amt_str} jama kiye?"

    if kind == "incomplete_amount_only" and amt_str:
        if lang == "en":
            return f"Who is {amt_str} for, and was it credit given or payment received?"
        if lang == "mr":
            return f"{amt_str} konasathi aahet aani udhar ki jama? Purna bola."
        return f"{amt_str} kis grahak ke liye hain aur udhaar hai ya jama? Poora bolein."

    if kind == "incomplete_customer_only" and cust_str:
        if lang == "en":
            return f"How much credit or payment do you want to record for {cust_str}?"
        if lang == "mr":
            return f"{cust_str} sathi kiti rupaye udhar ki jama lihayche aahet?"
        return f"{cust_str} ke liye kitne rupaye udhaar ya jama likhne hain?"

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


def _clean_candidate_name(raw_name: str) -> Optional[str]:
    stripped = raw_name.strip(" .,!?;:\"'")
    if not stripped:
        return None
    norm = normalize_customer_name(stripped)
    if norm in _NON_NAME_WORDS:
        return None
    tokens = stripped.split()
    if any(tok.lower() in _NON_NAME_WORDS for tok in tokens):
        # Trim leading non-name tokens if the final token(s) form a real name
        clean_tokens = [t for t in tokens if t.lower() not in _NON_NAME_WORDS and not re.fullmatch(r"[\d०-९.,]+", t)]
        if not clean_tokens:
            return None
        stripped = " ".join(clean_tokens)
    if re.fullmatch(r"[\d०-९.,]+", stripped):
        return None
    return stripped


def _extract_customer_name(transcript: str) -> Optional[str]:
    without_pronoun = _LEADING_PRONOUN_RE.sub("", transcript.strip())
    for pattern in (
        _POSTPOSITION_NAME_RE,
        _GIVEN_TO_NAME_RE,
        _RECEIVED_FROM_NAME_RE,
        _GAVE_INLINE_NAME_RE,
        _EN_SUBJECT_VERB_NAME_RE,
        _ANYWHERE_POSTPOSITION_NAME_RE,
    ):
        match = pattern.search(without_pronoun)
        if match:
            cleaned = _clean_candidate_name(match.group(1))
            if cleaned:
                return cleaned
    return None


def extract_customer_from_clarification(reply: str) -> Optional[str]:
    """Extract a customer name from a short clarification reply like 'Veda.', 'वेद', or 'Naam Veda hai'."""
    cleaned = reply.strip(" .,!?;:\"'")
    if not cleaned:
        return None

    direct = _extract_customer_name(cleaned)
    if direct:
        return direct

    stripped = re.sub(
        r"^(?:customer\s+name\s+is|customer\s+is|name\s+is|for|to|from|naam|grahak)\s+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    stripped = re.sub(
        r"\s+(?:hai|aahe|ahe|ke\s+liye|ko|का|के\s+लिए|है|आहे)$",
        "",
        stripped,
        flags=re.IGNORECASE,
    )
    stripped = stripped.strip(" .,!?;:\"'")
    tokens = stripped.split()
    if 1 <= len(tokens) <= 3:
        return _clean_candidate_name(stripped)
    return None


def resolve_direction_from_clarification(reply: str) -> Optional[str]:
    """Interpret a natural clarification reply for ambiguous transaction direction.

    Returns 'CREDIT_GIVEN', 'PAYMENT_RECEIVED', or None if unclear.
    """
    cleaned = reply.strip().lower()
    if not cleaned:
        return None

    payment_cues = (
        rf"{WB_L}(?:paid\s+me|he\s+paid|she\s+paid|they\s+paid|paid|received|payment\s+mila|mila|mile|jama|clear\s+kiya|usne\s+diye|unhone\s+diye|usne\s+diya|unhone\s+diya|ग्राहक\s+ने\s+दिए|जमा|मिले|मिला|उसने\s+दिए){WB_R}"
    )
    credit_cues = (
        rf"{WB_L}(?:i\s+gave|gave\s+him|gave\s+her|gave|given|udhaar\s+diya|udhar\s+diya|udhaar|udhar|credit|maine\s+diye|maine\s+diya|diya\s+hai|उधार\s+दिया|उधार|मैंने\s+दिए|मैंने\s+दिया){WB_R}"
    )

    has_payment = bool(re.search(payment_cues, cleaned, re.IGNORECASE))
    has_credit = bool(re.search(credit_cues, cleaned, re.IGNORECASE))

    if has_payment and not has_credit:
        return "PAYMENT_RECEIVED"
    if has_credit and not has_payment:
        return "CREDIT_GIVEN"
    return None


def _classify_single_clause(clause: str, has_amount: bool = True) -> Optional[str]:
    """Classify a single non-compound clause as CREDIT_GIVEN, PAYMENT_RECEIVED, or CASH_SALE."""
    if _CASH_SALE_RE.search(clause):
        return "CASH_SALE"
    if _EXPLICIT_CREDIT_RE.search(clause):
        return "CREDIT_GIVEN"
    # Declarative "<Name> ka <amount> baaki hai" (no question word) = credit due
    if has_amount and _BAAKI_RE.search(clause) and not _BALANCE_QUERY_CUE_RE.search(clause):
        return "CREDIT_GIVEN"
    if _KO_GIVEN_RE.search(clause) and not re.search(
        rf"{WB_L}(?:wapas|waapas|return){WB_R}", clause, re.IGNORECASE
    ):
        return "CREDIT_GIVEN"
    if _EXPLICIT_PAYMENT_RE.search(clause):
        return "PAYMENT_RECEIVED"
    if _BARE_GIVEN_VERB_RE.search(clause):
        if _CUSTOMER_NE_RE.search(clause):
            return "PAYMENT_RECEIVED"
        return "CREDIT_GIVEN"
    return None


def parse_mixed_clauses(transcript: str) -> tuple[list[tuple[str, int]], bool]:
    """Parse compound multi-action sentences into [(transaction_type, amount_paise), ...].

    Returns (actions, is_ambiguous). Only unambiguous >=2-action sentences return is_ambiguous=False.
    """
    if re.search(rf"{WB_L}(?:nahi|नहीं){WB_R}", transcript, re.IGNORECASE):
        return [], False
    if not _CLAUSE_SPLIT_RE.search(transcript):
        return [], False

    raw_parts = [p.strip(" ,.") for p in _CLAUSE_SPLIT_RE.split(transcript) if p.strip(" ,.")]
    if len(raw_parts) < 2:
        return [], False

    actions: list[tuple[str, int]] = []
    for part in raw_parts:
        amt_paise = normalize_amount_paise(part)
        tx_type = _classify_single_clause(part, has_amount=(amt_paise is not None))
        if amt_paise is not None and tx_type is not None:
            actions.append((tx_type, amt_paise))
        elif amt_paise is not None or tx_type is not None:
            return [], True

    if len(actions) >= 2:
        return actions, False
    return [], False


def classify_clarification_reason(
    transcript: str,
    extraction: LLMExtractionResult,
    amount_paise: Optional[int],
) -> Optional[ClarificationReason]:
    """Classify why clarification is needed without collapsing everything to UNKNOWN."""
    if not extraction.needs_clarification:
        return None
    if extraction.customer_name and amount_paise is not None and extraction.transaction_type is None:
        return "ambiguous_direction"
    if extraction.transaction_type is not None and amount_paise is not None and not extraction.customer_name:
        return "missing_customer"
    if extraction.transaction_type is not None and extraction.customer_name and amount_paise is None:
        return "missing_amount"
    if extraction.customer_name or amount_paise is not None or extraction.transaction_type is not None:
        return "incomplete_sentence"
    if transcript.strip():
        return "unrecognized_speech"
    return "unrecognized_speech"


def parse_with_local_fallback(
    transcript: str,
    language_hint: Optional[AppLanguage] = None,
) -> LLMExtractionResult:
    """Deterministic parser for core Hindi, Marathi, English, and Hinglish phrases."""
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

    # Targeted correction ("Veda ke 500 ko 50 kar do.") or pure inline correction ("500 nahi, 50 rupaye the.")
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

    if (_BALANCE_QUERY_CUE_RE.search(cleaned) or _BAAKI_RE.search(cleaned)) and amount_paise is None:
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

    tx_type = _classify_single_clause(cleaned, has_amount=(amount_paise is not None))

    # Ambiguous transaction direction when both customer & amount are present (e.g. "250 rupees to Ramesh")
    if tx_type is None:
        if customer_name and amount_paise is not None:
            return LLMExtractionResult(
                intent="UNKNOWN",
                customer_name=customer_name,
                amount=amount_rupees,
                language_detected=lang,
                confidence=0.6,
                needs_clarification=True,
                clarification_question=_clarification_prompt(
                    lang, "direction", customer_name=customer_name, amount_paise=amount_paise
                ),
            )
        if amount_paise is not None:
            return LLMExtractionResult(
                intent="UNKNOWN",
                amount=amount_rupees,
                language_detected=lang,
                confidence=0.45,
                needs_clarification=True,
                clarification_question=_clarification_prompt(
                    lang, "incomplete_amount_only", amount_paise=amount_paise
                ),
            )
        if customer_name:
            return LLMExtractionResult(
                intent="UNKNOWN",
                customer_name=customer_name,
                language_detected=lang,
                confidence=0.45,
                needs_clarification=True,
                clarification_question=_clarification_prompt(
                    lang, "incomplete_customer_only", customer_name=customer_name
                ),
            )
        return LLMExtractionResult(
            intent="UNKNOWN",
            language_detected=lang,
            confidence=0.2,
            needs_clarification=True,
            clarification_question=_clarification_prompt(lang, "repeat"),
        )

    intent = tx_type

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


def merge_clarification_reply(
    reply_transcript: str,
    ctx: ClarificationContext,
    language_hint: Optional[AppLanguage] = None,
) -> Optional[tuple[LLMExtractionResult, int, str]]:
    """Combine a multi-turn clarification reply with the original pending transaction."""
    if ctx.missing_field == "direction":
        resolved_type = resolve_direction_from_clarification(reply_transcript)
        if not resolved_type or not ctx.pending_customer_name or ctx.pending_amount_paise is None:
            return None
        merged = LLMExtractionResult(
            intent=resolved_type,
            customer_name=ctx.pending_customer_name,
            amount=ctx.pending_amount_paise / 100,
            transaction_type=resolved_type,
            language_detected=detect_language(ctx.original_transcript, language_hint),
            confidence=0.92,
            needs_clarification=False,
        )
        return merged, ctx.pending_amount_paise, f"{ctx.original_transcript} ({reply_transcript.strip()})"

    if ctx.missing_field == "customer":
        resolved_name = extract_customer_from_clarification(reply_transcript)
        if not resolved_name or ctx.pending_amount_paise is None:
            return None
        merged = LLMExtractionResult(
            intent=ctx.pending_intent,
            customer_name=resolved_name,
            amount=ctx.pending_amount_paise / 100,
            transaction_type=ctx.pending_transaction_type,
            language_detected=detect_language(ctx.original_transcript, language_hint),
            confidence=0.92,
            needs_clarification=False,
        )
        return merged, ctx.pending_amount_paise, f"{ctx.original_transcript} ({resolved_name})"

    resolved_paise = normalize_amount_paise(reply_transcript)
    if resolved_paise is None or resolved_paise <= 0 or not ctx.pending_customer_name:
        return None
    merged = LLMExtractionResult(
        intent=ctx.pending_intent,
        customer_name=ctx.pending_customer_name,
        amount=resolved_paise / 100,
        transaction_type=ctx.pending_transaction_type,
        language_detected=detect_language(ctx.original_transcript, language_hint),
        confidence=0.92,
        needs_clarification=False,
    )
    return merged, resolved_paise, f"{ctx.original_transcript} ({reply_transcript.strip()})"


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
        return (
            f"{name} ka pichla transaction hatana hai. Sahi hai?"
            if prefix
            else "Pichla transaction hatana hai. Sahi hai?"
        )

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
