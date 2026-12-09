"""تبدیل و تجزیه تاریخ شمسی (جلالی) بدون هیچ کتابخانه بیرونی.

این ماژول پایه‌ی همه‌ی محاسبات تاریخ در برنامه است. الگوریتم تبدیل بر اساس
پیاده‌سازی مرجع jalaali (Khayyam/Borkowski) نوشته شده و با سال‌های ۱۳۰۰ تا
۱۵۰۰ خورشیدی آزمایش شده است.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"

MONTH_NAMES = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]

WEEKDAY_NAMES = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"]

_BREAKS = [
    -61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181, 1210,
    1635, 2060, 2097, 2192, 2262, 2324, 2394, 2456, 3178,
]


def to_ascii_digits(value) -> str:
    """همه‌ی ارقام فارسی/عربی را به ارقام لاتین تبدیل می‌کند."""
    if value is None:
        return ""
    text = str(value)
    table = {ord(p): str(i) for i, p in enumerate(PERSIAN_DIGITS)}
    table.update({ord(a): str(i) for i, a in enumerate(ARABIC_DIGITS)})
    return text.translate(table)


def _trunc_div(a: int, b: int) -> int:
    """تقسیم با برش به سمت صفر (رفتار Math.trunc در جاوااسکریپت)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def _js_mod(a: int, b: int) -> int:
    return a - _trunc_div(a, b) * b


def _jal_cal(jy: int):
    """محاسبه‌ی کبیسه بودن سال جلالی و روز شروع آن در تقویم میلادی."""
    if jy < _BREAKS[0] or jy >= _BREAKS[-1]:
        raise ValueError(f"سال شمسی خارج از محدوده است: {jy}")
    gy = jy + 621
    leap_j = -14
    jp = _BREAKS[0]
    jump = 0
    for i in range(1, len(_BREAKS)):
        jm = _BREAKS[i]
        jump = jm - jp
        if jy < jm:
            break
        leap_j += _trunc_div(jump, 33) * 8 + _trunc_div(_js_mod(jump, 33), 4)
        jp = jm
    n = jy - jp
    leap_j += _trunc_div(n, 33) * 8 + _trunc_div(_js_mod(n, 33) + 3, 4)
    if _js_mod(jump, 33) == 4 and jump - n == 4:
        leap_j += 1

    leap_g = _trunc_div(gy, 4) - _trunc_div((_trunc_div(gy, 100) + 1) * 3, 4) - 150
    march = 20 + leap_j - leap_g
    if jump - n < 6:
        n = n - jump + _trunc_div(jump + 4, 33) * 33
    leap = _js_mod(_js_mod(n + 1, 33) - 1, 4)
    if leap == -1:
        leap = 4
    return leap, gy, march


def is_leap_jalali(jy: int) -> bool:
    return _jal_cal(jy)[0] == 0


def jalali_month_length(jy: int, jm: int) -> int:
    if 1 <= jm <= 6:
        return 31
    if 7 <= jm <= 11:
        return 30
    if jm == 12:
        return 30 if is_leap_jalali(jy) else 29
    raise ValueError(f"ماه نامعتبر: {jm}")


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> date:
    """تاریخ شمسی را به میلادی تبدیل می‌کند."""
    if not (1 <= jm <= 12):
        raise ValueError(f"ماه نامعتبر: {jm}")
    if jd < 1 or jd > jalali_month_length(jy, jm):
        raise ValueError(f"روز نامعتبر برای {jy}/{jm}: {jd}")
    _leap, gy, march = _jal_cal(jy)
    # تعداد روزهای گذشته از ابتدای سال شمسی
    if jm <= 7:
        days_before = (jm - 1) * 31
    else:
        days_before = 186 + (jm - 7) * 30
    start = date(gy, 3, march)
    return start + timedelta(days=days_before + jd - 1)


def gregorian_to_jalali(g: date) -> tuple[int, int, int]:
    """تاریخ میلادی را به شمسی تبدیل می‌کند."""
    gy = g.year
    # سال شمسی حدسی، سپس اصلاح
    jy = gy - 621
    # روز شروع سال شمسی jy
    try:
        leap, gyy, march = _jal_cal(jy)
    except ValueError:
        jy = max(min(jy, _BREAKS[-2] - 1), _BREAKS[0])
        leap, gyy, march = _jal_cal(jy)
    start = date(gyy, 3, march)
    if g < start:
        jy -= 1
        leap, gyy, march = _jal_cal(jy)
        start = date(gyy, 3, march)
    elif g >= date(gyy + 1, 3, _jal_cal(jy + 1)[2]):
        jy += 1
        leap, gyy, march = _jal_cal(jy)
        start = date(gyy, 3, march)
    delta = (g - start).days
    if delta < 186:
        jm = delta // 31 + 1
        jd = delta % 31 + 1
    else:
        remainder = delta - 186
        jm = remainder // 30 + 7
        jd = remainder % 30 + 1
    return jy, jm, jd


def today_jalali() -> tuple[int, int, int]:
    return gregorian_to_jalali(date.today())


def jalali_str(g: date | datetime | None, sep: str = "/") -> str:
    """تاریخ میلادی را به رشته‌ی شمسی «۱۴۰۳/۰۹/۱۵» تبدیل می‌کند."""
    if g is None:
        return ""
    if isinstance(g, datetime):
        g = g.date()
    jy, jm, jd = gregorian_to_jalali(g)
    return f"{jy:04d}{sep}{jm:02d}{sep}{jd:02d}"


def jalali_long_str(g: date | datetime | None) -> str:
    """مثل «۱۵ آذر ۱۴۰۳»."""
    if g is None:
        return ""
    if isinstance(g, datetime):
        g = g.date()
    jy, jm, jd = gregorian_to_jalali(g)
    return f"{jd} {MONTH_NAMES[jm - 1]} {jy}"


def weekday_name(g: date) -> str:
    # date.weekday(): دوشنبه=0 ... یکشنبه=6 ؛ شنبه باید 0 شود
    return WEEKDAY_NAMES[(g.weekday() + 2) % 7]


_MONTH_LOOKUP = {name: i + 1 for i, name in enumerate(MONTH_NAMES)}
_MONTH_LOOKUP.update(
    {
        "امرداد": 5,
        "اسفندماه": 12,
        "فروردین‌ماه": 1,
    }
)

_SEPARATORS = re.compile(r"[\s/\\.\-_،,]+")
_NUM_RE = re.compile(r"\d+")


def parse_jalali_date(value, default_year: int | None = None, two_part_order: str = "day_month"):
    """تجزیه‌ی یک مقدار سلول اکسل به تاریخ.

    ورودی می‌تواند تاریخ میلادی واقعی اکسل، عدد سریال، یا متن شمسی باشد.

    خروجی: (تاریخ میلادی یا None، سال شمسی، ماه شمسی، روز شمسی یا None، هشدار)
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, None, None, None, "empty"

    if isinstance(value, datetime):
        g = value.date()
        jy, jm, jd = gregorian_to_jalali(g)
        return g, jy, jm, jd, ""

    if isinstance(value, date):
        jy, jm, jd = gregorian_to_jalali(value)
        return value, jy, jm, jd, ""

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        num = float(value)
        if num.is_integer():
            n = int(num)
            # سریال تاریخ اکسل (میلادی)
            if 20000 <= n <= 80000:
                try:
                    g = (datetime(1899, 12, 30) + timedelta(days=n)).date()
                except OverflowError:
                    return None, None, None, None, "serial"
                jy, jm, jd = gregorian_to_jalali(g)
                return g, jy, jm, jd, ""
            text = str(n)
        else:
            return None, None, None, None, "float"
    else:
        text = to_ascii_digits(value).strip()

    text = text.replace("\u200c", " ").strip()
    # حذف بخش زمان در صورت وجود
    if re.match(r"^\d{4}-\d{2}-\d{2}[ T]", text):
        text = text.replace("T", " ").split(" ")[0]
    digits = _NUM_RE.findall(text)

    # حالت «۲۵ اسفند» یا «اسفند ۲۵»
    found_month = next((m for m in _MONTH_LOOKUP if m in text), None)
    if found_month:
        jm = _MONTH_LOOKUP[found_month]
        nums = [int(d) for d in digits]
        jd = next((n for n in nums if 1 <= n <= 31), None)
        jy = next((n for n in nums if 1200 <= n <= 1600), None) or default_year
        if jd and jy:
            return _safe_jalali(jy, jm, jd, "month_name")
        return None, jy, jm, jd, "month_name_without_day"

    if not digits:
        return None, None, None, None, "unparsed"

    nums = [int(d) for d in digits]
    if len(nums) >= 3:
        y, a, b = nums[0], nums[1], nums[2]
        if 1200 <= y <= 1600:  # سال شمسی
            jy, jm, jd = y, a, b
            if jm > 12 and jd <= 12:  # ترتیب اشتباه ماه/روز
                jm, jd = jd, jm
                return _safe_jalali(jy, jm, jd, "jalali_swapped")
            return _safe_jalali(jy, jm, jd, "")
        if 1900 <= y <= 2200:  # سال میلادی
            try:
                g = date(y, a, b)
            except ValueError:
                if a > 12 and b <= 12:
                    try:
                        g = date(y, b, a)
                    except ValueError:
                        return None, None, None, None, "invalid_gregorian"
                else:
                    return None, None, None, None, "invalid_gregorian"
            jy, jm, jd = gregorian_to_jalali(g)
            return g, jy, jm, jd, ""
        # حالت ۱۳۹۵/۱/۲۵ که دو رقم اول جدا شده؟ یا عدد ۸ رقمی
        return None, None, None, None, "unknown_3part"

    if len(nums) == 2:
        a, b = nums
        if default_year is None:
            return None, None, None, None, "no_default_year"
        if two_part_order == "month_day":
            jm, jd = a, b
        else:
            jd, jm = a, b
        if jm > 12 and jd <= 12:
            jm, jd = jd, jm
            return _safe_jalali(default_year, jm, jd, "two_part_swapped")
        return _safe_jalali(default_year, jm, jd, "")

    # یک عدد: می‌تواند ۸ رقمی (۱۳۹۵۰۹۱۵) یا ۶ رقمی یا ۴ رقمی بی‌معنی باشد
    n = nums[0]
    if 13000101 <= n <= 15001231:
        y, rest = divmod(n, 10000)
        m, d = divmod(rest, 100)
        return _safe_jalali(y, m, d, "compact")
    return None, None, None, None, "single_number"


def _safe_jalali(jy, jm, jd, warning: str):
    try:
        g = jalali_to_gregorian(jy, jm, jd)
    except ValueError:
        return None, jy, jm, jd, "invalid_jalali"
    return g, jy, jm, jd, warning


def detect_two_part_order(samples, default_year: int | None = None) -> str:
    """تشخیص ترتیب «روز/ماه» یا «ماه/روز» از روی داده‌ها.

    قاعده: ماه هیچ‌وقت بیشتر از ۱۲ نیست، پس هر فیلدی که در داده‌ها بزرگ‌تر از ۱۲
    دیده شود قطعاً روز است. اگر شواهد کافی نبود، پیش‌فرض ایرانی «روز/ماه».
    """
    day_first = 0
    month_first = 0
    for value in samples:
        if value is None or isinstance(value, (date, datetime)):
            continue
        text = to_ascii_digits(value)
        nums = [int(x) for x in _NUM_RE.findall(text)]
        if len(nums) < 2:
            continue
        a, b = nums[0], nums[1]
        if 1200 <= a <= 1600:  # تاریخ کامل است
            continue
        if a > 12 and b <= 12:
            day_first += 1
        elif b > 12 and a <= 12:
            month_first += 1
    if month_first > day_first:
        return "month_day"
    return "day_month"


def jalali_month_bounds(year: int, month: int) -> tuple[date, date]:
    """اولین و آخرین روز ماه شمسی به میلادی."""
    first = jalali_to_gregorian(year, month, 1)
    last = jalali_to_gregorian(year, month, jalali_month_length(year, month))
    return first, last


def date_to_jalali_parts(g: date) -> tuple[int, int, int]:
    return gregorian_to_jalali(g)
