import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import pytest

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


def test_hindi_colloquial_amounts_to_paise():
    assert normalize_amount_paise("derh sau rupaye") == 15000
    assert normalize_amount_paise("dhai sau") == 25000
    assert normalize_amount_paise("sawa sau") == 12500
    assert normalize_amount_paise("paune do sau") == 17500
    assert normalize_amount_paise("saade teen sau") == 35000
    assert normalize_amount_paise("ek hazaar") == 100000
    assert normalize_amount_paise("hazaar") == 100000
    assert normalize_amount_paise("ek lakh") == 10000000
    assert normalize_amount_paise("पाँच सौ रुपए") == 50000
    assert normalize_amount_paise("दो हज़ार पाँच सौ") == 250000
    assert normalize_amount_paise("५०० रुपये") == 50000


def test_marathi_colloquial_amounts_to_paise():
    assert normalize_amount_paise("didshe rupaye") == 15000
    assert normalize_amount_paise("adichshe rupaye") == 25000
    assert normalize_amount_paise("दीडशे") == 15000
    assert normalize_amount_paise("अडीचशे") == 25000
    assert normalize_amount_paise("पाचशे रुपये") == 50000
    assert normalize_amount_paise("शंभर रुपये") == 10000


def test_negative_zero_and_verb_do_rejected_as_amounts():
    assert normalize_amount_paise("-500 rupaye") is None
    assert normalize_amount_paise("minus 200 rupees") is None
    assert normalize_amount_paise("0 rupaye") is None
    assert normalize_amount_paise("zero rupees") is None
    assert normalize_amount_paise("Ruko, pichla transaction hata do") is None


def test_inline_correction_uses_final_amount():
    assert normalize_amount_paise("Sharma ko 800 udhaar likho... arey nahi, 800 nahi 80 rupaye the.") == 8000
    assert normalize_amount_paise("500 nahi, 50 rupaye the.") == 5000


def test_extract_correction_amounts_pairs():
    assert extract_correction_amounts("Sharma ji ke 500 ko 50 kar do.") == (50000, 5000)
    assert extract_correction_amounts("500 nahi, 50 rupaye the.") == (50000, 5000)
    assert extract_correction_amounts("badal kar 75 kar do") == (None, 7500)


def test_rupees_to_paise_exact_decimal_no_float_drift():
    assert rupees_to_paise("19.99") == 1999
    assert rupees_to_paise(125.5) == 12550
    with pytest.raises(ValueError):
        rupees_to_paise(float("nan"))
    with pytest.raises(ValueError):
        rupees_to_paise(float("inf"))


def test_indian_digit_grouping_formatting():
    assert format_inr_from_paise(40000) == "₹400"
    assert format_inr_from_paise(10000000) == "₹1,00,000"
    assert format_inr_from_paise(12550) == "₹125.50"
    assert format_inr_from_paise(-50000) == "-₹500"


def test_customer_name_normalization_strips_honorifics():
    assert normalize_customer_name("Sharma ji") == "sharma"
    assert normalize_customer_name("Ramesh Sharma Ji") == "ramesh sharma"
    assert normalize_customer_name("Patil Kaka") == "patil"
    assert normalize_customer_name("Sunita Tai") == "sunita"
    assert normalize_customer_name("Gupta Bhai") == "gupta"
    assert normalize_customer_name("वेद जी") == "वेद"


def test_whatsapp_phone_normalization_and_url_encoding():
    assert normalize_whatsapp_phone("98765 43210") == "919876543210"
    assert normalize_whatsapp_phone("09876543210") == "919876543210"
    assert normalize_whatsapp_phone("+91 98765-43210") == "919876543210"
    assert normalize_whatsapp_phone(None) is None
    assert normalize_whatsapp_phone("12345") is None
    assert normalize_whatsapp_phone("0000000000") is None
    assert normalize_whatsapp_phone("abc9876543") is None

    msg_hi = build_whatsapp_reminder_message("Sharma", 50000, "hi")
    msg_mr = build_whatsapp_reminder_message("Sharma", 50000, "mr")
    msg_en = build_whatsapp_reminder_message("Sharma", 50000, "en")
    assert "Sharma" in msg_hi and "₹500" in msg_hi
    assert "Sharma" in msg_mr and "₹500" in msg_mr
    assert "Sharma" in msg_en and "₹500" in msg_en

    url = build_whatsapp_url("919876543210", msg_hi)
    assert url.startswith("https://wa.me/919876543210?text=")
    assert " " not in url
    assert "%E2%82%B9500" in url
