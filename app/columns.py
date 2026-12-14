"""تشخیص هوشمند ستون‌های فایل‌های ورودی.

روش کار: امتیازدهی ترکیبی «عنوان ستون» + «محتوای ستون» و انتخاب بهترین
تخصیص. بنابراین اگر ستون‌ها جابه‌جا شوند، نامشان تغییر کند، یا فایل حتی
ردیف عنوان نداشته باشد، باز هم تشخیص درست انجام می‌شود.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .classifier import UNKNOWN, ServiceClassifier
from .jalali import detect_two_part_order
from .normalize import (
    digits_only,
    key_text,
    looks_like_date,
    looks_like_national_code,
    national_code_is_valid,
    normalize_text,
    to_number,
)

HIS_FIELDS = [
    "patient_name", "date", "national_code", "doctor_name", "service",
    "tariff_amount", "patient_share", "organization_share",
]
INSURANCE_FIELDS = [
    "national_code", "patient_name", "prescription_type", "date",
    "doctor_name", "tracking_code",
]

FIELD_LABELS = {
    "patient_name": "نام و نام خانوادگی بیمار",
    "date": "تاریخ",
    "national_code": "کد ملی بیمار",
    "doctor_name": "نام پزشک",
    "service": "نوع خدمت",
    "prescription_type": "نوع نسخه / نوع خدمت",
    "tariff_amount": "مبلغ تعرفه",
    "patient_share": "مبلغ سهم بیمار",
    "organization_share": "مبلغ سهم سازمان",
    "tracking_code": "کد رهگیری",
}

SYNONYMS: dict[str, list[str]] = {
    "patient_name": [
        "نام و نام خانوادگی", "نام ونام خانوادگی", "نام و نام خانوادگی بیمار",
        "نام ونام خانوادگی بیمار", "نام بیمار", "مشخصات بیمار", "نام کامل",
        "نام و نامخانوادگی", "نام خانوادگی و نام", "بیمار", "نام", "full name",
        "patient name", "patient", "name", "fullname", "اسم بیمار", "نام بیمه شده",
        "نام و نام خانوادگی بیمه شده",
    ],
    "national_code": [
        "کد ملی", "کد ملی بیمار", "کد ملی بیمه شده", "شماره ملی", "کد ملی/شناسه",
        "شناسه ملی", "کد ملی شخص", "ملی", "ش ملی", "national code", "nationalid",
        "national id", "nid", "کد ملی بیمار",
    ],
    "date": [
        "تاریخ", "تاریخ نسخه", "تاریخ ویزیت", "تاریخ خدمت", "تاریخ مراجعه",
        "تاریخ ثبت", "تاریخ پذیرش", "روز و ماه", "روز", "تاریخ شمسی", "تاریخ/روز",
        "date", "visit date", "service date", "prescription date", "تاریخ ارائه خدمت",
    ],
    "doctor_name": [
        "نام پزشک", "پزشک", "نام پزشک معالج", "پزشک معالج", "نام دکتر", "دکتر",
        "نام پزشکی", "پزشك", "پزشک/مطب", "doctor", "physician", "doctor name",
        "نام پزشک/مطب", "کد پزشک",
    ],
    "service": [
        "خدمت", "شرح خدمت", "شرح خدمات", "شرح خدمت/دارو", "خدمات", "شرح", "آیتم",
        "نوع خدمت", "خدمت ارائه شده", "شرح خدمت ارائه شده", "کالا/خدمت", "اقلام",
        "service", "item", "description", "service name", "شرح کالا/خدمت",
    ],
    "prescription_type": [
        "نوع نسخه", "نوع خدمت", "نوع", "نوع ویزیت", "نوع دارو", "نوع مدرک",
        "نوع بیمه", "نوع نسخه/خدمت", "نوع ارائه خدمت", "نوع سند", "نوع پرونده",
        "type", "prescription type", "document type", "نوع پذیرش", "شرح خدمت",
    ],
    "tariff_amount": [
        "مبلغ تعرفه", "تعرفه", "مبلغ تعرفه خدمت", "تعرفه خدمت", "مبلغ کل",
        "مبلغ صورت‌حساب", "مبلغ صورتحساب", "مبلغ ویزیت", "مبلغ خدمت", "مبلغ",
        "هزینه", "هزینه خدمت", "tariff", "amount", "total amount", "price",
    ],
    "patient_share": [
        "سهم بیمار", "مبلغ سهم بیمار", "سهم پرداختی بیمار", "پرداختی بیمار",
        "سهم مردم", "سهم بیمار (ریال)", "patient share", "patient amount",
    ],
    "organization_share": [
        "سهم سازمان", "مبلغ سهم سازمان", "سهم بیمه", "سهم سازمان بیمه",
        "سهم بیمه‌گر", "سهم بیمه گر", "سهم پرداختی سازمان", "سهم سازمان (ریال)",
        "organization share", "insurance share", "org share",
    ],
    "tracking_code": [
        "کد رهگیری", "شماره رهگیری", "کد پیگیری", "شماره پیگیری",
        "کد رهگیری نسخه", "شماره نسخه", "کد نسخه", "tracking code", "tracking",
        "referral code", "کد رهگیری بیمه",
    ],
}

REQUIRED_FIELDS = {
    "his": ["patient_name", "date"],
    "insurance": ["date"],
}

_HEADER_STRONG = 88
_HEADER_WEAK = 50
_CONTENT_STRONG = 70


class ParseError(Exception):
    """خطای قابل نمایش به کاربر هنگام خواندن فایل."""

    def __init__(self, message: str, detail: str = ""):
        super().__init__(message)
        self.message = message
        self.detail = detail


@dataclass
class ColumnMapping:
    field: str
    column: int
    header: str
    score: float
    source: str = "header+content"

    @property
    def label(self) -> str:
        return FIELD_LABELS.get(self.field, self.field)


@dataclass
class DetectionResult:
    kind: str
    header_row: int | None
    mapping: dict[str, ColumnMapping] = field(default_factory=dict)
    date_order: str = "day_month"
    warnings: list[str] = field(default_factory=list)
    column_count: int = 0
    header_values: list = field(default_factory=list)

    @property
    def missing_required(self) -> list[str]:
        return [f for f in REQUIRED_FIELDS[self.kind] if f not in self.mapping]

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "header_row": self.header_row,
            "header_values": [_safe_header(v) for v in self.header_values],
            "column_count": self.column_count,
            "date_order": self.date_order,
            "warnings": self.warnings,
            "mapping": {
                f: {
                    "column": m.column,
                    "header": _safe_header(m.header),
                    "score": round(m.score, 1),
                    "label": m.label,
                    "source": m.source,
                }
                for f, m in self.mapping.items()
            },
        }


def _safe_header(value) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return re.sub(r"\s+", " ", text)[:80]


def _header_score(field_name: str, header) -> float:
    h = key_text(header)
    if not h:
        return 0.0
    best = 0.0
    for syn in SYNONYMS[field_name]:
        s = key_text(syn)
        if not s:
            continue
        if h == s:
            return 100.0
        if len(s) >= 4 and s in h:
            best = max(best, _HEADER_STRONG)
        elif len(h) >= 4 and h in s:
            # فقط وقتی عنوان کوتاه‌تر بخش بزرگی از عنوان مرجع را بسازد
            if len(h) >= 0.6 * len(s):
                best = max(best, 72.0)
        else:
            # شباهت در سطح کاراکتر برای غلط تایپی
            from difflib import SequenceMatcher

            ratio = SequenceMatcher(None, h, s).ratio()
            if ratio >= 0.82:
                best = max(best, 55.0 + ratio * 30)
    return best


def _column_values(rows: list[list], column: int, limit: int = 60) -> list:
    values = []
    for row in rows:
        if column < len(row):
            value = row[column]
            if value is not None and str(value).strip() != "":
                values.append(value)
            if len(values) >= limit:
                break
    return values


def _content_scores(kind: str, rows: list[list], cols: int, doctors: list[str],
                    classifier: ServiceClassifier) -> dict[str, list[float]]:
    scores = {f: [0.0] * cols for f in (HIS_FIELDS if kind == "his" else INSURANCE_FIELDS)}
    all_fields = set(scores)
    doctor_keys = {key_text(d) for d in doctors if d}

    for col in range(cols):
        values = _column_values(rows, col)
        if not values:
            continue
        count = len(values)
        texts = [normalize_text(v) for v in values]
        non_empty = [t for t in texts if t]
        if not non_empty:
            continue

        code_ratio = sum(1 for v in values if looks_like_national_code(v)) / count
        date_ratio = sum(1 for v in values if looks_like_date(v)) / count
        persian_word_ratio = sum(
            1 for t in non_empty
            if len(t.split()) >= 2 and not re.search(r"\d", t) and re.search(r"[\u0600-\u06FF]", t)
        ) / count
        doctor_hit = sum(1 for v in values if key_text(v) in doctor_keys) / count if doctor_keys else 0.0
        dr_title = sum(1 for t in non_empty if t.startswith("دکتر") or " دکتر" in t) / count
        classified = [classifier.classify(v) for v in values]
        known_ratio = sum(1 for c in classified if c.category != UNKNOWN) / count
        unique_ratio = len({t for t in non_empty}) / max(1, len(non_empty))
        avg_words = sum(len(t.split()) for t in non_empty) / max(1, len(non_empty))
        numeric_ratio = sum(1 for v in values if to_number(v) is not None) / count
        short_ratio = sum(1 for t in non_empty if len(t) <= 18) / max(1, len(non_empty))

        if "national_code" in all_fields:
            score = 0.0
            if code_ratio >= 0.75:
                score = 96.0
            elif code_ratio >= 0.45:
                score = 62.0
            if score and all(len(digits_only(v)) == 10 for v in values[:20] if digits_only(v)):
                valid_ratio = sum(
                    1 for v in values if national_code_is_valid(digits_only(v).zfill(10))
                ) / count
                score += 4 * valid_ratio
            scores["national_code"][col] = min(score, 100)

        if "date" in all_fields:
            scores["date"][col] = 98.0 if date_ratio >= 0.75 else (55.0 if date_ratio >= 0.35 else 0.0)

        if "patient_name" in all_fields:
            score = 0.0
            if persian_word_ratio >= 0.6:
                score = 92.0
            elif persian_word_ratio >= 0.3:
                score = 60.0
            if score and numeric_ratio > 0.5:
                score *= 0.4
            scores["patient_name"][col] = score

        if "doctor_name" in all_fields:
            score = 0.0
            if doctor_hit >= 0.45:
                score = 100.0
            elif dr_title >= 0.4:
                score = 90.0
            elif persian_word_ratio >= 0.5 and avg_words <= 3 and unique_ratio < 0.6:
                score = 42.0
            scores["doctor_name"][col] = score

        if "service" in all_fields:
            score = 0.0
            if known_ratio >= 0.5:
                score = 96.0
            elif known_ratio >= 0.2:
                score = 60.0
            if score and unique_ratio < 0.25:
                score *= 0.7  # ستون خدمت معمولاً تنوع بالایی دارد
            scores["service"][col] = score

        if "tariff_amount" in all_fields or "patient_share" in all_fields or "organization_share" in all_fields:
            numbers = [to_number(v) for v in values]
            numeric_ratio_money = sum(1 for n in numbers if n is not None) / count
            if numeric_ratio_money >= 0.75 and code_ratio < 0.35 and date_ratio < 0.3:
                positive_ratio = sum(1 for n in numbers if n is not None and n >= 1000) / count
                score = 58.0 if positive_ratio >= 0.5 else 44.0
                for field in ("tariff_amount", "patient_share", "organization_share"):
                    if field in all_fields:
                        scores[field][col] = score

        if "tracking_code" in all_fields:
            distinct_ratio = unique_ratio
            alnum_ratio = sum(
                1 for t in non_empty if re.fullmatch(r"[0-9A-Za-z\-\/]{4,}", t)
            ) / max(1, len(non_empty))
            if distinct_ratio >= 0.6 and alnum_ratio >= 0.5 and code_ratio < 0.35:
                scores["tracking_code"][col] = 48.0

        if "prescription_type" in all_fields:
            score = 0.0
            if known_ratio >= 0.6 and short_ratio >= 0.7:
                score = 88.0
                if unique_ratio <= 0.35:
                    score += 10
            elif known_ratio >= 0.3:
                score = 55.0
            if numeric_ratio >= 0.9 and unique_ratio <= 0.3:
                score = max(score, 70.0)
            scores["prescription_type"][col] = min(score, 100)

    return scores


def _assign(kind: str, header_values: list, data_rows: list[list], cols: int,
            doctors: list[str], classifier: ServiceClassifier) -> tuple[dict[str, ColumnMapping], float]:
    fields = HIS_FIELDS if kind == "his" else INSURANCE_FIELDS
    content = _content_scores(kind, data_rows, cols, doctors, classifier)

    candidates: list[tuple[float, str, int, float, float]] = []
    for f in fields:
        for col in range(cols):
            h = _header_score(f, header_values[col]) if col < len(header_values) else 0.0
            c = content[f][col]
            if h < _HEADER_WEAK and c < _CONTENT_STRONG:
                continue
            total = 0.62 * h + 0.45 * c
            if h >= _HEADER_STRONG and c >= _CONTENT_STRONG:
                total += 8
            if h >= _HEADER_STRONG and c == 0:
                total = max(total, 55.0)  # عنوان قوی، محتوا متفاوت (مثلاً ستون خالی)
            candidates.append((total, f, col, h, c))

    candidates.sort(key=lambda item: item[0], reverse=True)
    used_cols: set[int] = set()
    mapping: dict[str, ColumnMapping] = {}
    for total, f, col, h, c in candidates:
        if f in mapping or col in used_cols:
            continue
        mapping[f] = ColumnMapping(
            field=f,
            column=col,
            header=_safe_header(header_values[col]) if col < len(header_values) else "",
            score=total,
            source="header+content" if h and c else ("header" if h else "content"),
        )
        used_cols.add(col)

    # امتیاز کل: پوشش فیلدهای ضروری + کیفیت
    score = sum(m.score for m in mapping.values())
    required = REQUIRED_FIELDS[kind]
    if all(f in mapping for f in required):
        score += 40
    if kind == "his" and "service" not in mapping and all(f in mapping for f in ("patient_name", "date")):
        score -= 20
    return mapping, score


def _row_looks_like_data(kind: str, values: list, cols: int, doctors: list[str],
                         classifier: ServiceClassifier) -> bool:
    """آیا ردیف انتخابی به‌عنوان عنوان، در واقع ردیف داده است؟ (فایل بدون عنوان)"""
    if not values:
        return False
    scores = _content_scores(kind, [values], cols, doctors, classifier)
    fields = HIS_FIELDS if kind == "his" else INSURANCE_FIELDS
    used_cols: set[int] = set()
    strong_fields = 0
    has_date = False
    has_code = False
    for field in fields:
        best_col, best_score = None, 0.0
        for col in range(cols):
            if col in used_cols:
                continue
            if scores[field][col] > best_score:
                best_col, best_score = col, scores[field][col]
        if best_col is not None and best_score >= 88:
            used_cols.add(best_col)
            strong_fields += 1
            if field == "date":
                has_date = True
            if field == "national_code":
                has_code = True
    return strong_fields >= 3 or (has_date and has_code)


def detect_columns(kind: str, rows: list[list], doctors: list[str] | None = None,
                   classifier: ServiceClassifier | None = None,
                   max_header_scan: int = 15) -> DetectionResult:
    """تشخیص ردیف عنوان و ستون‌ها در یک صفحه‌ی اکسل."""
    if not rows:
        raise ParseError("فایل خالی است یا هیچ داده‌ای ندارد.")
    doctors = doctors or []
    classifier = classifier or ServiceClassifier()
    cols = max((len(r) for r in rows[:60]), default=0)
    if cols == 0:
        raise ParseError("هیچ ستونی در فایل پیدا نشد.")

    # توجه: ردیف‌های خالی حذف نمی‌شوند تا شماره ردیف عنوان با فایل اصلی یکی بماند.
    data_rows = rows
    best: tuple[float, int, dict[str, ColumnMapping]] | None = None
    for hr in range(min(max_header_scan, len(data_rows))):
        header_values = list(data_rows[hr])
        below = data_rows[hr + 1: hr + 81]
        mapping, score = _assign(kind, header_values, below, cols, doctors, classifier)
        if best is None or score > best[0]:
            best = (score, hr, mapping)

    use_headerless = False
    header_row: int | None = None
    mapping: dict[str, ColumnMapping] = {}
    if best:
        _, hr, candidate_mapping = best
        if all(f in candidate_mapping for f in REQUIRED_FIELDS[kind]):
            header_row, mapping = hr, candidate_mapping
        else:
            use_headerless = True
    else:
        use_headerless = True

    if (
        not use_headerless
        and header_row is not None
        and header_row < len(data_rows)
        and _row_looks_like_data(kind, list(data_rows[header_row]), cols, doctors, classifier)
    ):
        use_headerless = True

    if use_headerless:
        # فایل بدون ردیف عنوان: فقط بر اساس محتوا
        body = data_rows
        content = _content_scores(kind, body, cols, doctors, classifier)
        mapping = {}
        used = set()
        candidates = []
        for f in (HIS_FIELDS if kind == "his" else INSURANCE_FIELDS):
            for col in range(cols):
                if content[f][col] >= 55:
                    candidates.append((content[f][col], f, col))
        occupied_header = 0
        for row in data_rows[:1]:
            occupied_header = sum(1 for v in row if isinstance(v, str) and normalize_text(v))
        for score, f, col in sorted(candidates, reverse=True):
            if f in mapping or col in used:
                continue
            mapping[f] = ColumnMapping(
                field=f, column=col,
                header=_safe_header(body[0][col]) if body and col < len(body[0]) else "",
                score=score, source="content",
            )
            used.add(col)
        if occupied_header >= 3 and len(mapping) < len(REQUIRED_FIELDS[kind]):
            pass
        header_row = None

    result = DetectionResult(
        kind=kind,
        header_row=header_row,
        mapping=mapping,
        column_count=cols,
        header_values=(data_rows[header_row] if header_row is not None and header_row < len(data_rows) else []),
    )

    missing = result.missing_required
    if missing:
        detected = "، ".join(m.label for m in mapping.values()) or "هیچ ستونی"
        raise ParseError(
            "ستون‌های اصلی فایل شناسایی نشد: " + "، ".join(FIELD_LABELS[f] for f in missing),
            f"ستون‌های شناسایی‌شده: {detected}. لطفاً عنوان ستون‌ها را اصلاح کنید یا از بخش «نقشه‌ی ستون‌ها» به‌صورت دستی انتخاب کنید.",
        )

    # تشخیص ترتیب روز/ماه
    if "date" in mapping:
        data_start = (header_row + 1) if header_row is not None else 0
        date_values = [
            row[mapping["date"].column]
            for row in data_rows[data_start: data_start + 300]
            if mapping["date"].column < len(row)
        ]
        result.date_order = detect_two_part_order(date_values)
        if result.date_order == "month_day":
            result.warnings.append(
                "ترتیب تاریخ در فایل «ماه/روز» تشخیص داده شد؛ در صورت اشتباه بودن، ترتیب را در تنظیمات اجرا تغییر دهید."
            )

    if "national_code" not in mapping:
        result.warnings.append(
            "ستون کد ملی در فایل پیدا نشد؛ تطبیق بیماران بر اساس نام انجام می‌شود و ممکن است دقت آن کمتر باشد."
        )
    if kind == "his" and "doctor_name" not in mapping:
        result.warnings.append("ستون نام پزشک پیدا نشد؛ همه‌ی ردیف‌های فایل به پزشک انتخاب‌شده نسبت داده می‌شوند.")
    if kind == "his" and "service" not in mapping:
        result.warnings.append("ستون خدمت پیدا نشد؛ دسته‌بندی خدمات ممکن نیست.")

    return result


def row_to_record_dict(kind: str, mapping: dict[str, ColumnMapping], row: list) -> dict:
    out = {}
    for f, m in mapping.items():
        out[f] = row[m.column] if m.column < len(row) else None
    return out


def preview_rows(rows: list[list], detection: DetectionResult, limit: int = 8) -> list[dict]:
    data_start = (detection.header_row + 1) if detection.header_row is not None else 0
    out = []
    for row in rows[data_start:]:
        if not any(v not in (None, "") for v in row):
            continue
        record = row_to_record_dict(detection.kind, detection.mapping, row)
        out.append({k: _safe_header(v) for k, v in record.items()})
        if len(out) >= limit:
            break
    return out
