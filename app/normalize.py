"""نرمال‌سازی متن فارسی، کد ملی و نام بیماران."""
from __future__ import annotations

import re
import unicodedata

from .jalali import to_ascii_digits

_DIACRITICS = re.compile(r"[\u064b-\u0652\u0670\u0640]")
_NON_WORD = re.compile(r"[^\w\s\u0600-\u06FF]+", re.UNICODE)
_SPACES = re.compile(r"\s+")

_HONORIFICS = (
    "آقای", "آقا", "خانم", "سرکار", "جناب", "دکتر", "دكتر", "مهندس", "حاج", "حاجیه",
    "مرحوم", "مرحومه", "سید", "سیده", "استاد", "دکتری",
)

_NAME_STOP_PREFIXES = ("بن", "ابن")

_CHAR_MAP = str.maketrans(
    {
        "ي": "ی",
        "ك": "ک",
        "ۀ": "ه",
        "ة": "ه",
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ؤ": "و",
        "ئ": "ی",
        "ى": "ی",
        "​": "",
        "‌": " ",
        "٪": "%",
        "٫": ".",
    }
)


def normalize_text(value) -> str:
    """نرمال‌سازی پایه: یکسان‌سازی حروف فارسی، حذف اعراب و فاصله‌های اضافه."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFC", to_ascii_digits(value))
    text = text.translate(_CHAR_MAP)
    text = _DIACRITICS.sub("", text)
    text = text.replace("\u200c", " ")
    text = _NON_WORD.sub(" ", text)
    text = _SPACES.sub(" ", text).strip()
    return text


def key_text(value) -> str:
    """کلید مقایسه‌ی متن: بدون فاصله و یکسان‌شده (برای تطبیق عنوان ستون‌ها)."""
    return normalize_text(value).replace(" ", "").lower()


def normalize_name(value) -> str:
    """نام نمایشی: نرمال‌شده، بدون القاب، با فاصله‌ی یکسان."""
    text = normalize_text(value)
    parts = [p for p in text.split(" ") if p]
    while parts and parts[0] in _HONORIFICS:
        parts.pop(0)
    return " ".join(parts)


def name_key(value) -> str:
    """کلید تطبیق نام: بدون القاب، بدون فاصله، مرتب‌شده بر اساس کلمات؟"""
    text = normalize_name(value)
    return text.replace(" ", "")


def sorted_name_key(value) -> str:
    """کلید مقاوم به جابه‌جایی نام و نام خانوادگی."""
    text = normalize_name(value)
    tokens = sorted(t for t in text.split(" ") if t)
    return "".join(tokens)


def digits_only(value) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return re.sub(r"\D", "", to_ascii_digits(value if value is not None else ""))


def normalize_national_code(value) -> str:
    """کد ملی را به رشته‌ی ۱۰ رقمی تبدیل می‌کند (صفرهای ابتدایی که اکسل حذف کرده را برمی‌گرداند)."""
    digits = digits_only(value)
    if not digits:
        return ""
    if len(digits) == 9:
        digits = "0" + digits
    elif len(digits) > 10:
        # اگر عددی مثل 14031234567 آمده باشد، آخرین ۱۰ رقم منطقی‌تر است
        digits = digits[-10:]
    return digits


def national_code_is_valid(code: str) -> bool:
    """اعتبارسنجی رقم کنترل کد ملی ایران."""
    if not code or len(code) != 10 or not code.isdigit():
        return False
    if len(set(code)) == 1:
        return False
    check = int(code[9])
    total = sum(int(code[i]) * (10 - i) for i in range(9))
    rem = total % 11
    return check == rem if rem < 2 else check == 11 - rem


def patient_key(national_code: str, patient_name: str) -> str:
    """کلید تطبیق بیمار: کد ملی معتبر در اولویت، در غیر این صورت نام مرتب‌شده."""
    if national_code and len(national_code) == 10:
        return "N" + national_code
    if national_code:
        return "N" + national_code.zfill(10)
    key = sorted_name_key(patient_name)
    return ("P" + key) if key else ""


def to_number(value):
    """تبدیل امن سلول به عدد (برای مبالغ و تعداد)."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = to_ascii_digits(value)
    for token in ("٬", ",", "،", " ", "\u200c", "ریال", "ريال", "تومان", "تومن"):
        text = text.replace(token, "")
    text = text.replace("٫", ".").strip()
    try:
        return float(text)
    except ValueError:
        return None


def looks_like_date(value) -> bool:
    """آیا مقدار شبیه تاریخ است؟ (برای تشخیص خودکار ستون تاریخ)"""
    from datetime import date, datetime

    if isinstance(value, (date, datetime)):
        return True
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return 20000 <= float(value) <= 80000
    text = to_ascii_digits(value or "").strip()
    if not text:
        return False
    if re.search(r"\d{1,4}\s*[/\-.،]\s*\d{1,2}\s*[/\-.،]\s*\d{1,2}", text):
        return True
    if re.fullmatch(r"\d{1,2}\s*[/\-.،]\s*\d{1,2}", text):
        return True
    if re.fullmatch(r"1[34]\d{6}", text):
        return True
    return False


def looks_like_national_code(value) -> bool:
    text = digits_only(value)
    return len(text) in (9, 10)


def is_blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def cell_str(value) -> str:
    """تبدیل سلول به رشته‌ی تمیز برای ذخیره در دیتابیس."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()
