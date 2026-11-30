"""Deterministic normalization and Indian currency formatting utilities."""

from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation
from typing import Optional
from urllib.parse import quote

# Custom word boundaries that treat the full Devanagari block (including vowel matras
# and combining marks) as word characters, fixing Python \b failures on 'को', 'पाँच', etc.
WB_L = r"(?<![A-Za-z0-9_\u0900-\u097F])"
WB_R = r"(?![A-Za-z0-9_\u0900-\u097F])"

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

HONORIFICS = {
    "ji",
    "jee",
    "bhai",
    "bhaiya",
    "bhau",
    "kaka",
    "kaki",
    "mama",
    "mami",
    "chacha",
    "chachi",
    "tai",
    "didi",
    "sahab",
    "saab",
    "dada",
    "sheth",
    "seth",
    "sir",
    "madam",
    "shri",
    "smt",
    "जी",
    "भाई",
    "भैया",
    "काका",
    "ताई",
    "साहब",
    "दादा",
    "भाऊ",
    "शेट",
    "श्री",
}

NUMBER_WORDS = {
    "ek": 1,
    "एक": 1,
    "one": 1,
    "do": 2,
    "don": 2,
    "दो": 2,
    "दोन": 2,
    "two": 2,
    "teen": 3,
    "tin": 3,
    "तीन": 3,
    "three": 3,
    "char": 4,
    "chaar": 4,
    "चार": 4,
    "four": 4,
    "panch": 5,
    "paanch": 5,
    "पांच": 5,
    "पाँच": 5,
    "पाच": 5,
    "five": 5,
    "chhah": 6,
    "chhe": 6,
    "saha": 6,
    "छह": 6,
    "छः": 6,
    "सहा": 6,
    "six": 6,
    "saat": 7,
    "sat": 7,
    "सात": 7,
    "seven": 7,
    "aath": 8,
    "ath": 8,
    "आठ": 8,
    "eight": 8,
    "nau": 9,
    "नौ": 9,
    "नऊ": 9,
    "nine": 9,
    "das": 10,
    "दस": 10,
    "दहा": 10,
    "ten": 10,
    "gyarah": 11,
    "ग्यारह": 11,
    "अकरा": 11,
    "eleven": 11,
    "barah": 12,
    "बारह": 12,
    "बारा": 12,
    "twelve": 12,
    "pandrah": 15,
    "पंद्रह": 15,
    "पंधरा": 15,
    "fifteen": 15,
    "bees": 20,
    "vis": 20,
    "बीस": 20,
    "वीस": 20,
    "twenty": 20,
    "pachchees": 25,
    "pachis": 25,
    "पच्चीस": 25,
    "पंचवीस": 25,
    "tees": 30,
    "tis": 30,
    "तीस": 30,
    "thirty": 30,
    "chalis": 40,
    "chalees": 40,
    "चालीस": 40,
    "चाळीस": 40,
    "forty": 40,
    "pachas": 50,
    "pachaas": 50,
    "पचास": 50,
    "पन्नास": 50,
    "fifty": 50,
    "saath": 60,
    "साठ": 60,
    "sixty": 60,
    "sattar": 70,
    "सत्तर": 70,
    "seventy": 70,
    "assi": 80,
    "अस्सी": 80,
    "ऐंशी": 80,
    "eighty": 80,
    "nabbe": 90,
    "नब्बे": 90,
    "नव्वद": 90,
    "ninety": 90,
}

# Exact compound words in Marathi/Hindi that include scale + number together
COMPOUND_NUMBER_PAISE = {
    "didshe": 15000,
    "deedshe": 15000,
    "did she": 15000,
    "दीडशे": 15000,
    "adichshe": 25000,
    "adich she": 25000,
    "अडीचशे": 25000,
    "derh sau": 15000,
    "dedh sau": 15000,
    "डेढ़ सौ": 15000,
    "dhai sau": 25000,
    "adhai sau": 25000,
    "ढाई सौ": 25000,
    "sawa sau": 12500,
    "sava sau": 12500,
    "सवा सौ": 12500,
    "paune do sau": 17500,
    "पौने दो सौ": 17500,
    "saade teen sau": 35000,
    "sadhe teen sau": 35000,
    "साढ़े तीन सौ": 35000,
    "shambhar": 10000,
    "शंभर": 10000,
    "donshe": 20000,
    "दोनशे": 20000,
    "teenshe": 30000,
    "तीनशे": 30000,
    "charshe": 40000,
    "चारशे": 40000,
    "pachshe": 50000,
    "पाचशे": 50000,
    "sahashe": 60000,
    "सहाशे": 60000,
    "saatshe": 70000,
    "सातशे": 70000,
    "aathshe": 80000,
    "आठशे": 80000,
    "naushe": 90000,
    "नऊशे": 90000,
}

SCALES = {
    "sau": 100,
    "so": 100,
    "सौ": 100,
    "शे": 100,
    "hundred": 100,
    "hazaar": 1000,
    "hajar": 1000,
    "hazar": 1000,
    "हजार": 1000,
    "हज़ार": 1000,
    "thousand": 1000,
    "lakh": 100000,
    "lac": 100000,
    "लाख": 100000,
}

_CORRECTION_SPLIT_RE = re.compile(
    rf"(?:{WB_L}(?:arey\s+)?nahi{WB_R}|{WB_L}na{WB_R}|{WB_L}नहीं{WB_R}|{WB_L}actually{WB_R}|{WB_L}sorry{WB_R})",
    re.IGNORECASE,
)

# Hindi/Marathi verb phrases where 'do' means 'give/do', never the number 2
_VERB_DO_RE = re.compile(
    rf"{WB_L}(?:hata|kar|likh|bata|de|bhej|mitao|radd|clear|udhaar|udhar)\s+do{WB_R}",
    re.IGNORECASE,
)

_NEGATIVE_OR_ZERO_RE = re.compile(
    rf"(?:(?:^|\s)-\s*\d|{WB_L}minus\s+\d|{WB_L}(?:zero|shunya|शून्य){WB_R}|{WB_L}0+(?:\.0+)?\s*(?:rupaye|rupees|rs|₹|रुपए|रुपये)?{WB_R})",
    re.IGNORECASE,
)


def rupees_to_paise(amount: int | float | str | Decimal) -> int:
    """Convert a rupee amount to exact integer paise using Decimal arithmetic."""
    if isinstance(amount, bool):
        raise ValueError("Boolean is not a valid monetary amount")
    if isinstance(amount, float) and (math.isnan(amount) or math.isinf(amount)):
        raise ValueError("Non-finite amount")
    try:
        dec = Decimal(str(amount).replace(",", "").strip())
    except (InvalidOperation, AttributeError) as exc:
        raise ValueError(f"Invalid monetary amount: {amount!r}") from exc

    if not dec.is_finite():
        raise ValueError("Non-finite amount")

    paise_dec = (dec * Decimal("100")).quantize(Decimal("1"))
    return int(paise_dec)


def format_inr_from_paise(amount_paise: int) -> str:
    """Format integer paise using ₹ and Indian digit grouping (e.g., ₹1,00,000)."""
    sign = "-" if amount_paise < 0 else ""
    abs_paise = abs(int(amount_paise))
    rupees, paise = divmod(abs_paise, 100)

    s = str(rupees)
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        formatted_rupees = ",".join(groups) + "," + last3
    else:
        formatted_rupees = s

    if paise:
        return f"{sign}₹{formatted_rupees}.{paise:02d}"
    return f"{sign}₹{formatted_rupees}"


def extract_correction_clause(text: str) -> str:
    """If the user corrects themselves inline (e.g. '500 nahi, 50'), return the corrected tail."""
    parts = _CORRECTION_SPLIT_RE.split(text)
    if len(parts) <= 1:
        return text
    for segment in reversed(parts):
        cleaned = segment.strip(" ,.!?;:")
        if cleaned:
            return cleaned
    return text


_CORRECTION_PAIR_RE = re.compile(
    r"(?P<old>\d[\d,]*(?:\.\d{1,2})?)\s*(?:rupaye|rupees|rs|₹|रुपए|रुपये)?\s*"
    r"(?:nahi|नहीं|ko|को|ki\s+jagah|badal\s*kar)\s*,?\s*"
    r"(?P<new>\d[\d,]*(?:\.\d{1,2})?)",
    re.IGNORECASE,
)


def extract_correction_amounts(text: str) -> tuple[Optional[int], Optional[int]]:
    """Extract (old_amount_paise, new_amount_paise) from correction phrases when present."""
    if not text or not text.strip():
        return None, None
    normalized_digits = text.translate(_DEVANAGARI_DIGITS)
    match = _CORRECTION_PAIR_RE.search(normalized_digits)
    if match:
        old_p = rupees_to_paise(match.group("old"))
        new_p = rupees_to_paise(match.group("new"))
        return (old_p if old_p > 0 else None), (new_p if new_p > 0 else None)
    return None, normalize_amount_paise(normalized_digits)


def _parse_base_number(token: str) -> Optional[int]:
    cleaned = token.replace(",", "").strip()
    if re.fullmatch(r"\d+", cleaned):
        return int(cleaned)
    return NUMBER_WORDS.get(cleaned)


def normalize_amount_paise(text: str) -> Optional[int]:
    """Extract and normalize Hindi, Marathi, or English amounts into integer paise.

    Respects inline self-corrections like '800 nahi 80 rupaye the'.
    Returns None when no valid positive amount can be found (or for negative/zero amounts).
    """
    if not text or not text.strip():
        return None

    target_text = extract_correction_clause(text).translate(_DEVANAGARI_DIGITS)
    lowered = re.sub(r"\s+", " ", target_text.lower()).strip()

    # Reject explicit negative or zero amounts (never coerce -500 to +500)
    if _NEGATIVE_OR_ZERO_RE.search(lowered):
        return None

    # Strip Hindi/Marathi verb particle 'do' (e.g. 'hata do', 'kar do') before word-number parsing
    word_safe = _VERB_DO_RE.sub(" ", lowered)

    # 1. Exact colloquial / compound Hindi & Marathi phrases
    for phrase, paise_val in COMPOUND_NUMBER_PAISE.items():
        if re.search(rf"{WB_L}{re.escape(phrase)}{WB_R}", word_safe):
            return paise_val

    # 2. General fractional Hindi/Marathi multipliers:
    #    derh/dedh <scale>, dhai <scale>, sawa <n> <scale>, saade <n> <scale>, paune <n> <scale>
    scale_pattern = "|".join(sorted(map(re.escape, SCALES.keys()), key=len, reverse=True))

    m_derh = re.search(rf"{WB_L}(?:derh|dedh|डेढ़){WB_R}\s+({scale_pattern}){WB_R}", word_safe)
    if m_derh:
        scale = SCALES[m_derh.group(1)]
        return (3 * scale * 100) // 2

    m_dhai = re.search(rf"{WB_L}(?:dhai|adhai|ढाई){WB_R}\s+({scale_pattern}){WB_R}", word_safe)
    if m_dhai:
        scale = SCALES[m_dhai.group(1)]
        return (5 * scale * 100) // 2

    m_frac = re.search(
        rf"{WB_L}(sawa|sava|सवा|saade|sadhe|साढ़े|paune|पौने){WB_R}\s+([^\s]+)(?:\s+({scale_pattern}){WB_R})?",
        word_safe,
    )
    if m_frac:
        prefix, num_tok, scale_tok = m_frac.group(1), m_frac.group(2), m_frac.group(3)
        base = _parse_base_number(num_tok)
        if base is not None:
            scale = SCALES[scale_tok] if scale_tok else 1
            if prefix in {"sawa", "sava", "सवा"}:
                quarter_units = 4 * base + 1
            elif prefix in {"saade", "sadhe", "साढ़े"}:
                quarter_units = 4 * base + 2
            else:  # paune = base - 0.25
                quarter_units = 4 * base - 1
            if quarter_units > 0:
                return (quarter_units * scale * 100) // 4

    # 3. Numeric digits (supports Indian commas e.g. 1,00,000 or decimals e.g. 250.50)
    #    Checked alongside scale multipliers like "5 hundred" / "5 सौ"
    m_num_scale = re.search(
        rf"{WB_L}(\d+(?:\.\d{{1,2}})?)\s+({scale_pattern}){WB_R}",
        word_safe,
    )
    if m_num_scale:
        val_paise = rupees_to_paise(m_num_scale.group(1)) * SCALES[m_num_scale.group(2)]
        return val_paise if val_paise > 0 else None

    m_digits = re.search(
        rf"{WB_L}(\d{{1,3}}(?:,\d{{2,3}})*(?:\.\d{{1,2}})?|\d+(?:\.\d{{1,2}})?){WB_R}",
        word_safe,
    )
    if m_digits:
        paise_val = rupees_to_paise(m_digits.group(1))
        return paise_val if paise_val > 0 else None

    # 4. Word-based numbers and scales (supports multi-scale e.g. "do hazaar paanch sau" = 2500)
    tokens = re.findall(r"[^\s,।.!?]+", word_safe)
    total_rupees = 0
    current_group = 0
    found_word_number = False

    for tok in tokens:
        if tok in SCALES:
            scale = SCALES[tok]
            multiplier = current_group if current_group > 0 else 1
            total_rupees += multiplier * scale
            current_group = 0
            found_word_number = True
        else:
            val = NUMBER_WORDS.get(tok)
            if val is not None:
                # Only treat 'do' as 2 when followed closely by a scale/currency or standalone reply
                if tok in {"do", "दो"} and len(tokens) > 2:
                    idx = tokens.index(tok)
                    next_tok = tokens[idx + 1] if idx + 1 < len(tokens) else ""
                    if next_tok not in SCALES and next_tok not in {
                        "rupaye",
                        "rupees",
                        "rs",
                        "रुपए",
                        "रुपये",
                    }:
                        continue
                current_group += val
                found_word_number = True

    total_rupees += current_group
    if found_word_number and total_rupees > 0:
        return total_rupees * 100

    return None


def normalize_customer_name(name: str) -> str:
    """Strip common Indian honorifics and normalize whitespace/casing for matching."""
    if not name:
        return ""
    cleaned = re.sub(r"[^\w\s\u0900-\u097F]", " ", name)
    tokens = [tok for tok in cleaned.strip().split() if tok]
    filtered = [tok.lower() for tok in tokens if tok.lower() not in HONORIFICS]
    return " ".join(filtered).strip()


def normalize_whatsapp_phone(phone: Optional[str]) -> Optional[str]:
    """Validate and normalize a phone number for wa.me click-to-chat links (digits only)."""
    if not phone:
        return None
    raw = phone.strip()
    if not raw or re.search(r"[A-Za-z]", raw):
        return None
    digits = re.sub(r"[\s\-\(\)\+]", "", raw)
    if not digits.isdigit():
        return None
    if len(set(digits)) == 1:
        return None
    if len(digits) == 10 and digits[0] in {"6", "7", "8", "9"}:
        return "91" + digits
    if len(digits) == 11 and digits.startswith("0") and digits[1] in {"6", "7", "8", "9"}:
        return "91" + digits[1:]
    if len(digits) == 12 and digits.startswith("91") and digits[2] in {"6", "7", "8", "9"}:
        return digits
    if raw.startswith("+") and 10 <= len(digits) <= 15:
        return digits
    return None


def build_whatsapp_reminder_message(
    customer_name: str,
    balance_paise: int,
    lang: str = "hi",
) -> str:
    """Generate a polite payment reminder message in Hindi, Marathi, or English."""
    formatted = format_inr_from_paise(balance_paise)
    if lang == "en":
        return (
            f"Hello {customer_name}, a polite reminder that your pending khata balance is "
            f"{formatted}. Please pay at your convenience. Thank you!"
        )
    if lang == "mr":
        return (
            f"Namaskar {customer_name}, tumchi {formatted} rakkam khatyat baki aahe. "
            f"Krupaya soyinusar jama karavi. Dhanyavaad!"
        )
    return (
        f"Namaste {customer_name} ji, aapka {formatted} udhaar baaki hai. "
        f"Kripya suvidha anusar jama kar dein. Dhanyavaad!"
    )


def build_whatsapp_url(normalized_phone: str, message: str) -> str:
    """Construct a properly percent-encoded WhatsApp click-to-chat URL."""
    return f"https://wa.me/{normalized_phone}?text={quote(message, safe='')}"
