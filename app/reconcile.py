"""موتور مغایرت‌گیری بین گزارش HIS و گزارش بیمه."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date

from .classifier import (
    CATEGORY_LABELS,
    DRUG,
    ENCOUNTER_CATEGORIES,
    PARACLINIC,
    SERVICE,
    UNKNOWN,
    VISIT,
    ServiceClassifier,
    category_label,
)
from .jalali import weekday_name
from .normalize import normalize_name
from .parsers import ParsedFile, ParsedRecord

TYPE_LABELS = {
    "his_only": "در HIS هست، در بیمه نیست",
    "insurance_only": "در بیمه هست، در HIS نیست",
    "matched": "مطابقت دارد",
    "duplicate": "تکراری",
}

TYPE_SHORT = {
    "his_only": "فقط HIS",
    "insurance_only": "فقط بیمه",
    "matched": "مطابق",
    "duplicate": "تکراری",
}


@dataclass
class ReconOptions:
    exclude_services: bool = True
    category_match_mode: str = "lenient"  # strict | lenient | ignore_category
    count_duplicates_as_mismatch: bool = False
    max_per_category_per_day: int = 1
    match_mode: str = "code"  # code | name | auto
    filter_period: bool = True
    include_other_doctors: bool = False
    date_order: str = "auto"  # auto | day_month | month_day
    auto_learn_services: bool = True
    auto_create_doctors: bool = True
    hospital_name: str = ""

    @classmethod
    def from_dict(cls, data: dict | None) -> "ReconOptions":
        data = data or {}
        mode = str(data.get("category_match_mode", "lenient"))
        if mode not in ("strict", "lenient", "ignore_category"):
            mode = "lenient"
        match_mode = str(data.get("match_mode", "code"))
        if match_mode not in ("code", "name", "auto"):
            match_mode = "code"
        date_order = str(data.get("date_order", "auto"))
        if date_order not in ("auto", "day_month", "month_day"):
            date_order = "auto"
        return cls(
            exclude_services=bool(data.get("exclude_services", True)),
            category_match_mode=mode,
            count_duplicates_as_mismatch=bool(data.get("count_duplicates_as_mismatch", False)),
            max_per_category_per_day=max(1, int(data.get("max_per_category_per_day", 1) or 1)),
            match_mode=match_mode,
            filter_period=bool(data.get("filter_period", True)),
            include_other_doctors=bool(data.get("include_other_doctors", False)),
            date_order=date_order,
            auto_learn_services=bool(data.get("auto_learn_services", True)),
            auto_create_doctors=bool(data.get("auto_create_doctors", True)),
            hospital_name=str(data.get("hospital_name", "")),
        )


@dataclass
class ReconResult:
    rows: dict[str, list[dict]] = field(default_factory=lambda: defaultdict(list))
    stats: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    unknown_values: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "rows": {k: v for k, v in self.rows.items()},
            "stats": self.stats,
            "warnings": self.warnings,
            "unknown_values": self.unknown_values,
        }


def _row_base(record: ParsedRecord, row_type: str, detail: str = "") -> dict:
    return {
        "type": row_type,
        "patient_name": record.patient_name,
        "national_code": record.national_code,
        "date": record.date.isoformat() if record.date else "",
        "jalali_date": record.jalali_date,
        "weekday": weekday_name(record.date) if record.date else "",
        "category": record.category,
        "category_label": category_label(record.category),
        "his_service": "",
        "insurance_type": "",
        "doctor_name": record.doctor_name,
        "detail": detail,
        "source_row": record.row_number,
        "tariff_amount": round(record.tariff_amount or 0, 2),
        "patient_share": round(record.patient_share or 0, 2),
        "organization_share": round(record.organization_share or 0, 2),
        "tracking_code": record.tracking_code or "",
        "insurance_tracking_code": "",
    }


def _pair_row(his: ParsedRecord | None, ins: ParsedRecord | None, row_type: str, detail: str) -> dict:
    base = his or ins
    row = _row_base(base, row_type, detail)
    if his:
        row["patient_name"] = his.patient_name or row["patient_name"]
        row["doctor_name"] = his.doctor_name
        row["his_service"] = his.service_text
        row["source_row"] = his.row_number
    if ins:
        row["insurance_type"] = ins.service_text
        row["insurance_tracking_code"] = ins.tracking_code or ""
        if not row["tracking_code"]:
            row["tracking_code"] = ins.tracking_code or ""
        if not row["patient_name"]:
            row["patient_name"] = ins.patient_name
    # دسته‌ی نمایش: اگر یک طرف مشخص است همان، وگرنه از طرف دیگر
    category = (his.category if his else None) or (ins.category if ins else UNKNOWN)
    row["category"] = category
    row["category_label"] = category_label(category)
    return row


def _group(records: list[ParsedRecord]) -> dict[tuple[str, date, str], list[ParsedRecord]]:
    grouped: dict[tuple[str, date, str], list[ParsedRecord]] = defaultdict(list)
    for record in records:
        if record.date is None:
            continue
        grouped[(record.patient_key, record.date, record.category)].append(record)
    for values in grouped.values():
        values.sort(key=lambda r: r.row_number)
    return grouped


def reconcile(his: ParsedFile, insurance: ParsedFile, options: ReconOptions | None = None) -> ReconResult:
    options = options or ReconOptions()
    result = ReconResult()
    warnings: list[str] = []

    his_groups = _group(his.records)
    ins_groups = _group(insurance.records)
    duplicate_counts: Counter = Counter()

    def keep_records(groups, source_label: str) -> list[ParsedRecord]:
        kept: list[ParsedRecord] = []
        for key, records in groups.items():
            category = key[2]
            # خدمات پزشکی محدودیت تعداد در روز ندارند
            limit = 10**9 if category == SERVICE else max(1, options.max_per_category_per_day)
            kept.extend(records[:limit])
            for extra in records[limit:]:
                duplicate_counts[source_label] += 1
                row = _row_base(
                    extra,
                    "duplicate",
                    f"{category_label(category)} تکراری در {source_label} "
                    f"(روز {extra.jalali_date}، تعداد {len(records)} مورد در یک روز)",
                )
                row["side"] = source_label
                row["duplicate_count"] = len(records)
                if source_label == "HIS":
                    row["his_service"] = extra.service_text
                else:
                    row["insurance_type"] = extra.service_text
                result.rows["duplicate"].append(row)
        return kept

    his_kept = keep_records(his_groups, "HIS")
    ins_kept = keep_records(ins_groups, "بیمه")
    result.rows["duplicate"].sort(key=lambda r: (r["jalali_date"], r["patient_name"], r["side"]))

    # ------------------------------------------------------- تفکیک خدمات
    if options.exclude_services:
        his_services = [r for r in his_kept if r.category == SERVICE]
        ins_services = [r for r in ins_kept if r.category == SERVICE]
        his_comparable = [r for r in his_kept if r.category != SERVICE]
        ins_comparable = [r for r in ins_kept if r.category != SERVICE]
    else:
        his_services, ins_services = [], []
        his_comparable, ins_comparable = his_kept, ins_kept

    his_by_day: dict[tuple[str, date], list[ParsedRecord]] = defaultdict(list)
    ins_by_day: dict[tuple[str, date], list[ParsedRecord]] = defaultdict(list)
    for record in his_comparable:
        his_by_day[(record.patient_key, record.date)].append(record)
    for record in ins_comparable:
        ins_by_day[(record.patient_key, record.date)].append(record)

    all_days = sorted(set(his_by_day) | set(ins_by_day), key=lambda k: (k[1], k[0]))
    matched_count = 0

    def bucket(records: list[ParsedRecord]) -> dict[str, list[ParsedRecord]]:
        out: dict[str, list[ParsedRecord]] = defaultdict(list)
        for record in records:
            out[record.category].append(record)
        for values in out.values():
            values.sort(key=lambda r: r.row_number)
        return out

    def take(values: list[ParsedRecord]) -> ParsedRecord:
        return values.pop(0)

    for day_key in all_days:
        his_bucket = bucket(his_by_day.get(day_key, []))
        ins_bucket = bucket(ins_by_day.get(day_key, []))

        if options.category_match_mode == "ignore_category":
            his_pool = [r for values in his_bucket.values() for r in values]
            ins_pool = [r for values in ins_bucket.values() for r in values]
            his_pool.sort(key=lambda r: r.row_number)
            ins_pool.sort(key=lambda r: r.row_number)
            while his_pool and ins_pool:
                result.rows["matched"].append(
                    _pair_row(his_pool.pop(0), ins_pool.pop(0), "matched", "مطابقت بر اساس بیمار و روز")
                )
                matched_count += 1
            for record in his_pool:
                result.rows["his_only"].append(
                    _pair_row(record, None, "his_only", "در گزارش بیمه ثبت نشده است")
                )
            for record in ins_pool:
                result.rows["insurance_only"].append(
                    _pair_row(None, record, "insurance_only", "در گزارش HIS ثبت نشده است")
                )
            continue

        # ۱) تطبیق دقیق دسته‌به‌دسته
        for category in (VISIT, DRUG, PARACLINIC, UNKNOWN, SERVICE):
            his_items = his_bucket.get(category, [])
            ins_items = ins_bucket.get(category, [])
            while his_items and ins_items:
                note = "مطابقت کامل"
                if category == UNKNOWN:
                    note = "مطابقت با دسته‌ی نامشخص"
                result.rows["matched"].append(_pair_row(take(his_items), take(ins_items), "matched", note))
                matched_count += 1

        # ۲) تطبیق تقریبی: نوع نامشخص جای خالی سایر دسته‌ها را پر می‌کند
        if options.category_match_mode == "lenient":
            for category in (VISIT, DRUG, PARACLINIC):
                his_items = his_bucket.get(category, [])
                ins_unknown = ins_bucket.get(UNKNOWN, [])
                while his_items and ins_unknown:
                    result.rows["matched"].append(
                        _pair_row(take(his_items), take(ins_unknown), "matched",
                                  "نوع نسخه در فایل بیمه نامشخص بود؛ تطبیق تقریبی انجام شد")
                    )
                    matched_count += 1
                ins_items = ins_bucket.get(category, [])
                his_unknown = his_bucket.get(UNKNOWN, [])
                while ins_items and his_unknown:
                    result.rows["matched"].append(
                        _pair_row(take(his_unknown), take(ins_items), "matched",
                                  "نوع خدمت در فایل HIS نامشخص بود؛ تطبیق تقریبی انجام شد")
                    )
                    matched_count += 1

        # ۳) باقی‌مانده‌ها مغایرت هستند
        for category in (VISIT, DRUG, PARACLINIC, UNKNOWN, SERVICE):
            for record in his_bucket.get(category, []):
                result.rows["his_only"].append(
                    _pair_row(record, None, "his_only", "در گزارش بیمه ثبت نشده است")
                )
            for record in ins_bucket.get(category, []):
                result.rows["insurance_only"].append(
                    _pair_row(None, record, "insurance_only", "در گزارش HIS ثبت نشده است")
                )

    # خدمات پزشکی: جدا از بسته ویزیت، همه ردیف‌ها گزارش می‌شوند
    for record in his_services:
        result.rows["service_only"].append(
            _pair_row(record, None, "service_only", "خدمت در HIS ثبت شده و در گزارش بیمه معادلی ندارد")
        )
    for record in ins_services:
        result.rows["insurance_service_only"].append(
            _pair_row(None, record, "insurance_service_only", "خدمت در بیمه ثبت شده و در HIS نیست")
        )

    if options.exclude_services and result.rows["service_only"]:
        warnings.append(
            f"{len(result.rows['service_only'])} خدمت پزشکی در HIS ثبت شده است که طبق تنظیمات "
            "از مغایرت ویزیت جدا شده و در شیت جداگانه گزارش می‌شود."
        )

    # --------------------------------------------------------------- مرتب‌سازی
    for key in ("his_only", "insurance_only", "matched", "service_only", "insurance_service_only"):
        result.rows[key].sort(
            key=lambda r: (r["jalali_date"], r["patient_name"], r["category_label"], r["source_row"])
        )

    # ------------------------------------------------------------------- آمار
    his_total = len(his.records)
    ins_total = len(insurance.records)
    his_only_count = len(result.rows["his_only"])
    ins_only_count = len(result.rows["insurance_only"])
    duplicate_count = len(result.rows["duplicate"])
    service_only_count = len(result.rows["service_only"])

    mismatch_total = his_only_count + ins_only_count
    if options.count_duplicates_as_mismatch:
        mismatch_total += duplicate_count
    denominator = matched_count + his_only_count + ins_only_count
    match_rate = round((matched_count / denominator * 100) if denominator else 0.0, 1)

    category_breakdown = []
    for category in (VISIT, DRUG, PARACLINIC, SERVICE, UNKNOWN):
        his_c = sum(1 for r in his.records if r.category == category)
        ins_c = sum(1 for r in insurance.records if r.category == category)
        rows_his_only = sum(1 for r in result.rows["his_only"] if r["category"] == category)
        rows_ins_only = sum(1 for r in result.rows["insurance_only"] if r["category"] == category)
        if his_c or ins_c:
            category_breakdown.append(
                {
                    "category": category,
                    "label": CATEGORY_LABELS[category],
                    "his": his_c,
                    "insurance": ins_c,
                    "his_only": rows_his_only,
                    "insurance_only": rows_ins_only,
                }
            )

    unknown_values = []
    if insurance.unknown_services:
        unknown_values.append(
            {
                "source": "بیمه",
                "field": "نوع نسخه",
                "values": insurance.unknown_services[:20],
                "hint": "این مقادیر در کاتالوگ خدمات تعریف نشده‌اند؛ برای دقت بیشتر آن‌ها را در بخش «کاتالوگ خدمات» دسته‌بندی کنید.",
            }
        )
    unknown_his = [v for v in his.unknown_services if v]
    if unknown_his:
        unknown_values.append(
            {
                "source": "HIS",
                "field": "خدمت",
                "values": unknown_his[:20],
                "hint": "این خدمات در کاتالوگ تعریف نشده‌اند و دسته‌ی «نامشخص» گرفته‌اند.",
            }
        )

    his_tariff_total = round(sum(r.tariff_amount for r in his.records), 2)
    his_patient_total = round(sum(r.patient_share for r in his.records), 2)
    his_org_total = round(sum(r.organization_share for r in his.records), 2)
    matched_org = round(sum(r.get("organization_share", 0) for r in result.rows["matched"]), 2)
    his_only_org = round(sum(r.get("organization_share", 0) for r in result.rows["his_only"]), 2)
    duplicate_his_org = round(
        sum(r.get("organization_share", 0) for r in result.rows["duplicate"] if r.get("side") == "HIS"), 2
    )
    service_org = round(sum(r.get("organization_share", 0) for r in result.rows["service_only"]), 2)
    lost_org = round(his_only_org + duplicate_his_org + (service_org if options.exclude_services else 0), 2)
    financial = {
        "his_tariff_total": his_tariff_total,
        "his_patient_share_total": his_patient_total,
        "his_organization_share_total": his_org_total,
        "matched_organization_share": matched_org,
        "his_only_organization_share": his_only_org,
        "duplicate_organization_share": duplicate_his_org,
        "service_organization_share": service_org,
        "lost_organization_share": lost_org,
        "recovery_rate": round((matched_org / his_org_total * 100) if his_org_total else 0.0, 1),
        "insurance_tracking_missing": insurance.stats.get("tracking_missing", 0),
        "his_rows_without_amount": sum(
            1 for r in his.records if not r.tariff_amount and not r.organization_share
        ),
    }

    stats = {
        "his_rows": his_total,
        "insurance_rows": ins_total,
        "his_after_dedupe": len(his_kept),
        "insurance_after_dedupe": len(ins_kept),
        "matched": matched_count,
        "his_only": his_only_count,
        "insurance_only": ins_only_count,
        "duplicate": duplicate_count,
        "service_only": service_only_count,
        "mismatch_total": mismatch_total,
        "match_rate": match_rate,
        "financial": financial,
        "lost_amount": lost_org,
        "his_amount_total": his_org_total,
        "paid_amount": matched_org,
        "recovery_rate": financial["recovery_rate"],
        "categories": category_breakdown,
        "duplicate_by_side": {"HIS": duplicate_counts.get("HIS", 0), "بیمه": duplicate_counts.get("بیمه", 0)},
        "options": {
            "exclude_services": options.exclude_services,
            "category_match_mode": options.category_match_mode,
            "count_duplicates_as_mismatch": options.count_duplicates_as_mismatch,
            "max_per_category_per_day": options.max_per_category_per_day,
        },
    }

    if options.category_match_mode == "lenient" and insurance.categories.get(UNKNOWN, 0) > 0:
        warnings.append(
            f"{insurance.categories.get(UNKNOWN, 0)} ردیف بیمه دارای «نوع نسخه» نامشخص است؛ "
            "تطبیق این ردیف‌ها به‌صورت تقریبی (بر اساس بیمار و روز) انجام شد."
        )

    result.warnings = warnings + his.warnings + insurance.warnings
    result.stats = stats
    result.unknown_values = unknown_values
    result.rows = dict(result.rows)
    return result


def build_unknown_service_suggestions(his: ParsedFile, insurance: ParsedFile,
                                      classifier: ServiceClassifier) -> list[dict]:
    """پیشنهاد افزودن مقادیر پرتکرار نامشخص به کاتالوگ."""
    suggestions = []
    for source, values in (("HIS", his.unknown_services), ("بیمه", insurance.unknown_services)):
        for value in values[:50]:
            classification = classifier.classify(value)
            suggestions.append(
                {
                    "source": source,
                    "value": value,
                    "suggested_category": classification.category,
                    "suggested_label": category_label(classification.category),
                    "confidence": classification.confidence,
                }
            )
    return suggestions
