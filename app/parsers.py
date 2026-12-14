"""تبدیل ردیف‌های خام اکسل به رکوردهای قابل مغایرت‌گیری."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from .classifier import UNKNOWN, ServiceClassifier, category_label
from .columns import DetectionResult, ParseError, preview_rows
from .jalali import MONTH_NAMES, jalali_str, parse_jalali_date
from .normalize import (
    cell_str,
    name_key,
    national_code_is_valid,
    normalize_name,
    normalize_national_code,
    to_number,
)

_TOTAL_MARKERS = ("جمع کل", "جمع", "total", "مجموع", "ردیف خالی")


@dataclass
class ParsedRecord:
    row_number: int
    source: str
    patient_name: str
    national_code: str
    code_valid: bool
    patient_key: str
    date: date | None
    jalali_date: str
    category: str
    service_text: str
    doctor_name: str
    tariff_amount: float = 0.0
    patient_share: float = 0.0
    organization_share: float = 0.0
    tracking_code: str = ""
    raw: dict = field(default_factory=dict)


@dataclass
class ParsedFile:
    source: str
    records: list[ParsedRecord]
    warnings: list[str]
    stats: dict
    unknown_services: list[str] = field(default_factory=list)
    preview: list[dict] = field(default_factory=list)

    @property
    def categories(self) -> Counter:
        return Counter(r.category for r in self.records)

    def to_summary(self) -> dict:
        return {
            "source": self.source,
            "total": len(self.records),
            "warnings": self.warnings,
            "stats": self.stats,
            "unknown_services": self.unknown_services[:30],
            "preview": self.preview,
        }


def _is_total_row(values: list[str]) -> bool:
    joined = " ".join(values)
    return any(marker in joined for marker in _TOTAL_MARKERS) and not any(ch.isdigit() for ch in joined)


def _match_doctor(doctor_value: str, doctor_names: set[str]) -> bool:
    """آیا نام پزشک ردیف با پزشک انتخاب‌شده یکی است؟"""
    if not doctor_names:
        return True
    value_key = name_key(doctor_value)
    if not value_key:
        return False
    for name in doctor_names:
        if value_key == name:
            return True
        if name and (name in value_key or value_key in name) and min(len(name), len(value_key)) >= 5:
            return True
    return False


def parse_records(
    rows: list[list],
    detection: DetectionResult,
    *,
    source: str,
    classifier: ServiceClassifier,
    year: int,
    month: int | None = None,
    two_part_order: str | None = None,
    filter_period: bool = True,
    doctor_aliases: set[str] | None = None,
    include_other_doctors: bool = False,
    match_mode: str = "code",
) -> ParsedFile:
    """تبدیل ردیف‌ها به رکورد. منبع: his یا insurance."""
    mapping = detection.mapping
    data_start = (detection.header_row + 1) if detection.header_row is not None else 0
    order = two_part_order or detection.date_order

    records: list[ParsedRecord] = []
    warnings: list[str] = []
    invalid_dates = 0
    missing_dates = 0
    out_of_period = 0
    other_doctor = 0
    total_rows = 0
    detected_periods: Counter = Counter()
    unknown_services: Counter = Counter()
    category_counts: Counter = Counter()
    tariff_total = 0.0
    patient_total = 0.0
    organization_total = 0.0
    tracking_missing = 0

    for idx in range(data_start, len(rows)):
        row = rows[idx]
        values = {f: (row[m.column] if m.column < len(row) else None) for f, m in mapping.items()}
        if not any(v not in (None, "") for v in values.values()):
            continue
        row_strs = [cell_str(v) for v in values.values()]
        if _is_total_row(row_strs):
            continue
        total_rows += 1

        national_code = normalize_national_code(values.get("national_code"))
        patient_name = normalize_name(values.get("patient_name"))
        code_valid = national_code_is_valid(national_code) if national_code else False

        # پزشک
        doctor_name = normalize_name(values.get("doctor_name")) or ""
        if source == "his" and doctor_aliases and doctor_name:
            if not _match_doctor(doctor_name, doctor_aliases):
                other_doctor += 1
                if not include_other_doctors:
                    continue

        # تاریخ
        raw_date = values.get("date")
        g_date, jy, jm, jd, warn = parse_jalali_date(raw_date, default_year=year, two_part_order=order)
        if g_date is None:
            if raw_date in (None, ""):
                missing_dates += 1
            else:
                invalid_dates += 1
            continue
        if jy is not None and jm is not None:
            detected_periods[(jy, jm)] += 1
        if filter_period:
            if jy is not None and jy != year:
                out_of_period += 1
                continue
            if month is not None and jm is not None and jm != month:
                out_of_period += 1
                continue

        # دسته‌ی خدمت
        if source == "his":
            service_text = cell_str(values.get("service"))
        else:
            service_text = cell_str(values.get("prescription_type"))
            # اگر فایل بیمه ستون خدمت هم داشت، متن دقیق‌تر را نگه می‌داریم
            if not service_text and "service" in values:
                service_text = cell_str(values.get("service"))
        classification = classifier.classify(service_text)
        category = classification.category
        if category == UNKNOWN and service_text:
            unknown_services[normalize_name(service_text)] += 1
        category_counts[category] += 1

        # کلید بیمار
        name_part = name_key(patient_name)
        if match_mode == "name":
            key = ("P" + name_part) if name_part else (("N" + national_code) if national_code else "")
        elif match_mode == "auto":
            if code_valid:
                key = "N" + national_code
            else:
                key = ("P" + name_part) if name_part else (("N" + national_code) if national_code else "")
        else:
            if national_code and len(national_code) == 10:
                key = "N" + national_code
            elif name_part:
                key = "P" + name_part
            else:
                key = ""

        if not key:
            continue

        tariff_amount = to_number(values.get("tariff_amount")) or 0.0
        patient_share = to_number(values.get("patient_share")) or 0.0
        organization_share = to_number(values.get("organization_share")) or 0.0
        tracking_code = cell_str(values.get("tracking_code"))
        tariff_total += tariff_amount
        patient_total += patient_share
        organization_total += organization_share

        records.append(
            ParsedRecord(
                row_number=idx + 1,
                source=source,
                patient_name=patient_name or national_code,
                national_code=national_code,
                code_valid=code_valid,
                patient_key=key,
                date=g_date,
                jalali_date=jalali_str(g_date),
                category=category,
                service_text=service_text,
                doctor_name=doctor_name,
                tariff_amount=tariff_amount,
                patient_share=patient_share,
                organization_share=organization_share,
                tracking_code=tracking_code,
                raw={k: cell_str(v) for k, v in values.items()},
            )
        )

    if not records:
        detail = (
            f"ردیف داده‌ی معتبر: {total_rows}، تاریخ نامعتبر: {invalid_dates}، "
            f"تاریخ خالی: {missing_dates}، خارج از بازه‌ی انتخابی: {out_of_period}، "
            f"مربوط به پزشک دیگر: {other_doctor}"
        )
        hint = " — بازه‌ی ماه/سال و ستون تاریخ را بررسی کنید."
        if total_rows == 0:
            hint = (
                " — هیچ ردیف داده‌ای زیر ردیف عنوان پیدا نشد؛ «مشاهده جزئیات فایل‌ها و نقشه ستون‌ها» را باز کنید "
                "و ردیف عنوان و ستون‌های انتخاب‌شده را بررسی کنید."
            )
        if other_doctor:
            hint += " همه‌ی ردیف‌ها به پزشک دیگری تعلق دارند؛ گزینهٔ «همهٔ پزشکان فایل — تفکیک خودکار» را انتخاب کنید."
        if (
            out_of_period
            and month is not None
            and len(detected_periods) == 1
            and sum(detected_periods.values()) == out_of_period
        ):
            found_year, found_month = next(iter(detected_periods))
            raise ParseError(
                f"همهٔ ردیف‌های فایل مربوط به {MONTH_NAMES[found_month - 1]} {found_year} هستند.",
                f"دورهٔ انتخابی ({MONTH_NAMES[month - 1]} {year}) با تاریخ فایل هم‌خوانی ندارد؛ "
                f"ماه و سال را مطابق فایل انتخاب کنید. {detail}",
            )
        raise ParseError("هیچ ردیف معتبری از فایل خوانده نشد.", detail + hint)

    if invalid_dates:
        warnings.append(f"{invalid_dates} ردیف به دلیل تاریخ نامعتبر نادیده گرفته شد.")
    if missing_dates:
        warnings.append(f"{missing_dates} ردیف بدون تاریخ نادیده گرفته شد.")
    if out_of_period and filter_period:
        warnings.append(f"{out_of_period} ردیف خارج از بازه‌ی ماه/سال انتخاب‌شده بود و نادیده گرفته شد.")
    if other_doctor:
        if include_other_doctors:
            warnings.append(
                f"{other_doctor} ردیف مربوط به پزشکان دیگر بود و طبق تنظیمات در مغایرت‌گیری لحاظ شد."
            )
        else:
            warnings.append(f"{other_doctor} ردیف مربوط به پزشک دیگر بود و کنار گذاشته شد.")
    if not national_code:
        pass

    if source == "insurance":
        tracking_missing = sum(1 for r in records if not r.tracking_code)

    stats = {
        "rows": total_rows,
        "accepted": len(records),
        "invalid_dates": invalid_dates,
        "missing_dates": missing_dates,
        "out_of_period": out_of_period,
        "other_doctor": other_doctor,
        "invalid_codes": sum(1 for r in records if r.national_code and not r.code_valid),
        "missing_codes": sum(1 for r in records if not r.national_code),
        "categories": {category_label(k): v for k, v in category_counts.items()},
        "date_order": order,
        "header_row": detection.header_row,
        "tariff_total": round(tariff_total, 2),
        "patient_share_total": round(patient_total, 2),
        "organization_share_total": round(organization_total, 2),
        "tracking_missing": tracking_missing,
    }

    unknown_sorted = [name for name, _ in unknown_services.most_common(50)]

    return ParsedFile(
        source=source,
        records=records,
        warnings=warnings,
        stats=stats,
        unknown_services=unknown_sorted,
        preview=preview_rows(rows, detection),
    )
