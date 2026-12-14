"""سیزده گزارش تحلیلی (شامل گزارش‌های مالی) و داده‌های داشبورد."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .classifier import CATEGORY_LABELS
from .jalali import today_jalali
from .models import Backup, Discrepancy, Doctor, Run, User

MONTH_LABELS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
                "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
WEEKDAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"]
TYPE_LABELS = {
    "his_only": "فقط HIS",
    "insurance_only": "فقط بیمه",
    "duplicate": "تکراری",
}
STATUS_LABELS = {"open": "بررسی نشده", "reviewed": "بررسی شد", "resolved": "حل شد"}


def _year_month_label(year: int, month: int | None = None) -> str:
    if month:
        return f"{MONTH_LABELS[month - 1]} {year}"
    return f"سال {year}"


def _scope_label(year: int, month: int | None, doctor_name: str | None) -> str:
    parts = [_year_month_label(year, month)]
    if doctor_name:
        parts.append(f"پزشک: {doctor_name}")
    return " | ".join(parts)


def _fetch(session: Session, year: int, month: int | None = None, doctor_id: int | None = None):
    stmt = (
        select(Discrepancy, Run)
        .join(Run, Discrepancy.run_id == Run.id)
        .where(Run.year == year)
    )
    if month:
        stmt = stmt.where(Run.month == month)
    if doctor_id:
        stmt = stmt.where(Run.doctor_id == doctor_id)
    return session.execute(stmt).all()


def _fetch_runs(session: Session, year: int, month: int | None = None, doctor_id: int | None = None):
    stmt = select(Run).where(Run.year == year)
    if month:
        stmt = stmt.where(Run.month == month)
    if doctor_id:
        stmt = stmt.where(Run.doctor_id == doctor_id)
    return list(session.execute(stmt).scalars())


def _run_stats(run: Run) -> dict:
    try:
        return json.loads(run.stats or "{}")
    except json.JSONDecodeError:
        return {}


def _pct(part: float, whole: float) -> float:
    return round(part / whole * 100, 1) if whole else 0.0


def _report(key, title, description, chart, columns, rows, series=None,
            label_key="label", summary="", totals=None, **extra) -> dict:
    return {
        "key": key,
        "title": title,
        "description": description,
        "chart": chart,
        "columns": columns,
        "rows": rows,
        "series": series or [],
        "label_key": label_key,
        "summary": summary,
        "totals": totals or {},
        **extra,
    }


def _col(key, label, kind="text", width=18, align="right"):
    return {"key": key, "label": label, "type": kind, "width": width, "align": align}


# --------------------------------------------------------------------------- #
# گزارش‌ها
# --------------------------------------------------------------------------- #
def report_top_doctors(session: Session, year: int, month=None, doctor_id=None) -> dict:
    rows = _fetch(session, year, month, doctor_id)
    runs = _fetch_runs(session, year, month, doctor_id)
    per_doctor: dict[int, dict] = {}
    for run in runs:
        stats = _run_stats(run)
        entry = per_doctor.setdefault(
            run.doctor_id or 0,
            {"label": run.doctor_name or "نامشخص", "runs": 0, "his_only": 0,
             "insurance_only": 0, "duplicate": 0, "matched": 0, "his_rows": 0},
        )
        entry["runs"] += 1
        entry["his_only"] += stats.get("his_only", 0)
        entry["insurance_only"] += stats.get("insurance_only", 0)
        entry["duplicate"] += stats.get("duplicate", 0)
        entry["matched"] += stats.get("matched", 0)
        entry["his_rows"] += stats.get("his_rows", 0)

    for entry in per_doctor.values():
        entry["total"] = entry["his_only"] + entry["insurance_only"]
        denominator = entry["matched"] + entry["total"]
        entry["match_rate"] = _pct(entry["matched"], denominator)

    data = sorted(per_doctor.values(), key=lambda e: (e["total"], e["duplicate"]), reverse=True)[:20]
    total_mismatch = sum(e["total"] for e in data)
    return _report(
        "top_doctors",
        "بیشترین مغایرت پزشکان",
        "پزشکانی که بیشترین مغایرت ویزیت بین HIS و بیمه را دارند.",
        "bar",
        [
            _col("label", "پزشک", width=28),
            _col("runs", "تعداد پرونده", "number", 12, "center"),
            _col("his_rows", "ویزیت HIS", "number", 12, "center"),
            _col("his_only", "فقط HIS", "number", 12, "center"),
            _col("insurance_only", "فقط بیمه", "number", 12, "center"),
            _col("duplicate", "تکراری", "number", 12, "center"),
            _col("total", "کل مغایرت", "number", 14, "center"),
            _col("match_rate", "نرخ تطابق", "percent", 14, "center"),
        ],
        data,
        series=[
            {"key": "his_only", "label": "فقط HIS", "color": "#ef4444"},
            {"key": "insurance_only", "label": "فقط بیمه", "color": "#f59e0b"},
            {"key": "duplicate", "label": "تکراری", "color": "#8b5cf6"},
        ],
        summary=f"کل مغایرت این بازه: {total_mismatch} مورد",
        totals={"total_mismatch": total_mismatch, "doctors": len(data)},
    )


def report_monthly_trend(session: Session, year: int, month=None, doctor_id=None) -> dict:
    rows = _fetch(session, year, month, doctor_id)
    buckets = {
        m: {"label": MONTH_LABELS[m - 1], "month": m, "his_only": 0,
            "insurance_only": 0, "duplicate": 0, "matched": 0}
        for m in range(1, 13)
    }
    for disc, run in rows:
        bucket = buckets.get(run.month)
        if not bucket:
            continue
        if disc.type in ("his_only", "insurance_only", "duplicate"):
            bucket[disc.type] += 1
        elif disc.type == "matched":
            bucket["matched"] += 1
    data = [buckets[m] for m in range(1, 13)]
    if month:
        data = [buckets[month]]
    total = sum(b["his_only"] + b["insurance_only"] for b in data)
    return _report(
        "monthly_trend",
        "روند ماهانه مغایرت‌ها",
        "تغییرات ماه‌به‌ماه مغایرت‌های HIS و بیمه در سال انتخابی.",
        "line",
        [
            _col("label", "ماه", width=16),
            _col("his_only", "فقط HIS", "number", 12, "center"),
            _col("insurance_only", "فقط بیمه", "number", 12, "center"),
            _col("duplicate", "تکراری", "number", 12, "center"),
            _col("matched", "مطابق", "number", 12, "center"),
        ],
        data,
        series=[
            {"key": "his_only", "label": "فقط HIS", "color": "#ef4444"},
            {"key": "insurance_only", "label": "فقط بیمه", "color": "#f59e0b"},
            {"key": "duplicate", "label": "تکراری", "color": "#8b5cf6"},
            {"key": "matched", "label": "مطابق", "color": "#10b981"},
        ],
        summary=f"مجموع مغایرت سال: {total} مورد",
        totals={"total_mismatch": total},
    )


def report_category_split(session: Session, year: int, month=None, doctor_id=None) -> dict:
    rows = _fetch(session, year, month, doctor_id)
    buckets: dict[str, dict] = {}
    for disc, _run in rows:
        if disc.type not in ("his_only", "insurance_only", "duplicate"):
            continue
        category = disc.category or "unknown"
        entry = buckets.setdefault(
            category,
            {"key": category, "label": CATEGORY_LABELS.get(category, category),
             "his_only": 0, "insurance_only": 0, "duplicate": 0},
        )
        entry[disc.type] += 1
    for entry in buckets.values():
        entry["total"] = entry["his_only"] + entry["insurance_only"] + entry["duplicate"]
    data = sorted(buckets.values(), key=lambda e: e["total"], reverse=True)
    total = sum(e["total"] for e in data)
    return _report(
        "category_split",
        "توزیع مغایرت بر اساس نوع خدمت",
        "سهم ویزیت، دارو، پاراکلینیک و خدمات از کل مغایرت‌ها.",
        "doughnut",
        [
            _col("label", "دسته خدمت", width=18),
            _col("his_only", "فقط HIS", "number", 12, "center"),
            _col("insurance_only", "فقط بیمه", "number", 12, "center"),
            _col("duplicate", "تکراری", "number", 12, "center"),
            _col("total", "جمع", "number", 12, "center"),
            _col("share", "سهم", "percent", 12, "center"),
        ],
        [{**row, "share": _pct(row["total"], total)} for row in data],
        series=[{"key": "total", "label": "تعداد مغایرت"}],
        summary=f"کل مغایرت: {total} مورد در {len(data)} دسته",
        totals={"total": total},
    )


def report_doctor_month_matrix(session: Session, year: int, month=None, doctor_id=None) -> dict:
    runs = _fetch_runs(session, year, None, doctor_id)
    per_doctor: dict[int, dict] = {}
    for run in runs:
        stats = _run_stats(run)
        entry = per_doctor.setdefault(
            run.doctor_id or 0,
            {"label": run.doctor_name or "نامشخص", **{f"m{m}": 0 for m in range(1, 13)}, "total": 0},
        )
        value = stats.get("his_only", 0) + stats.get("insurance_only", 0)
        entry[f"m{run.month}"] += value
        entry["total"] += value
    data = sorted(per_doctor.values(), key=lambda e: e["total"], reverse=True)
    columns = [_col("label", "پزشک", width=28)]
    columns += [_col(f"m{m}", MONTH_LABELS[m - 1], "number", 8, "center") for m in range(1, 13)]
    columns.append(_col("total", "جمع", "number", 10, "center"))
    return _report(
        "doctor_month_matrix",
        "ماتریس مغایرت پزشک × ماه",
        "جدول حرارتی مغایرت هر پزشک در هر ماه؛ خانه‌های پررنگ‌تر مغایرت بیشتری دارند.",
        "table",
        columns,
        data,
        label_key="label",
        summary=f"{len(data)} پزشک، مجموع مغایرت {sum(e['total'] for e in data)} مورد",
        heatmap=True,
    )


def report_match_rate(session: Session, year: int, month=None, doctor_id=None) -> dict:
    runs = _fetch_runs(session, year, month, doctor_id)
    per_doctor: dict[int, dict] = {}
    for run in runs:
        stats = _run_stats(run)
        entry = per_doctor.setdefault(
            run.doctor_id or 0,
            {"label": run.doctor_name or "نامشخص", "matched": 0,
             "his_only": 0, "insurance_only": 0, "runs": 0},
        )
        entry["matched"] += stats.get("matched", 0)
        entry["his_only"] += stats.get("his_only", 0)
        entry["insurance_only"] += stats.get("insurance_only", 0)
        entry["runs"] += 1
    for entry in per_doctor.values():
        denominator = entry["matched"] + entry["his_only"] + entry["insurance_only"]
        entry["match_rate"] = _pct(entry["matched"], denominator)
        entry["mismatch"] = entry["his_only"] + entry["insurance_only"]
    data = sorted(per_doctor.values(), key=lambda e: e["match_rate"], reverse=True)
    overall = _pct(
        sum(e["matched"] for e in data),
        sum(e["matched"] + e["mismatch"] for e in data),
    )
    return _report(
        "match_rate",
        "نرخ تطابق پزشکان",
        "درصد ویزیت‌هایی که بین HIS و بیمه کاملاً مطابقت دارند.",
        "bar_horizontal",
        [
            _col("label", "پزشک", width=28),
            _col("runs", "پرونده", "number", 10, "center"),
            _col("matched", "مطابق", "number", 10, "center"),
            _col("mismatch", "مغایرت", "number", 10, "center"),
            _col("match_rate", "نرخ تطابق", "percent", 14, "center"),
        ],
        data,
        series=[{"key": "match_rate", "label": "نرخ تطابق (%)", "color": "#10b981"}],
        summary=f"نرخ تطابق کل: {overall}%",
        totals={"match_rate": overall},
    )


def report_top_patients(session: Session, year: int, month=None, doctor_id=None) -> dict:
    rows = _fetch(session, year, month, doctor_id)
    patients: dict[str, dict] = {}
    for disc, run in rows:
        if disc.type not in ("his_only", "insurance_only", "duplicate"):
            continue
        key = disc.national_code or disc.patient_name
        entry = patients.setdefault(
            key,
            {"label": disc.patient_name or disc.national_code, "national_code": disc.national_code,
             "total": 0, "his_only": 0, "insurance_only": 0, "duplicate": 0,
             "dates": set(), "doctors": set()},
        )
        entry["total"] += 1
        entry[disc.type] += 1
        entry["dates"].add(disc.jalali_date)
        entry["doctors"].add(disc.doctor_name or run.doctor_name)
    data = sorted(patients.values(), key=lambda e: e["total"], reverse=True)[:25]
    for entry in data:
        entry["date_count"] = len([d for d in entry["dates"] if d])
        entry["doctor_count"] = len([d for d in entry["doctors"] if d])
        entry["last_date"] = max(entry["dates"]) if entry["dates"] else ""
        entry.pop("dates")
        entry.pop("doctors")
    return _report(
        "top_patients",
        "بیماران با بیشترین مغایرت",
        "بیمارانی که در بازه انتخابی بیشترین مغایرت را داشته‌اند (برای پیگیری پرونده).",
        "bar_horizontal",
        [
            _col("label", "بیمار", width=28),
            _col("national_code", "کد ملی", width=14, align="center"),
            _col("total", "کل مغایرت", "number", 12, "center"),
            _col("his_only", "فقط HIS", "number", 10, "center"),
            _col("insurance_only", "فقط بیمه", "number", 10, "center"),
            _col("duplicate", "تکراری", "number", 10, "center"),
            _col("doctor_count", "تعداد پزشک", "number", 10, "center"),
            _col("last_date", "آخرین تاریخ", width=14, align="center"),
        ],
        data,
        series=[{"key": "total", "label": "تعداد مغایرت"}],
        summary=f"{len(data)} بیمار پرتکرار",
    )


def report_review_status(session: Session, year: int, month=None, doctor_id=None) -> dict:
    rows = _fetch(session, year, month, doctor_id)
    status_map: dict[str, dict] = {}
    type_status: dict[str, dict] = defaultdict(lambda: {"open": 0, "reviewed": 0, "resolved": 0})
    total = 0
    for disc, _run in rows:
        if disc.type not in ("his_only", "insurance_only", "duplicate"):
            continue
        status = disc.status or "open"
        entry = status_map.setdefault(status, {"label": STATUS_LABELS.get(status, status), "status": status, "count": 0})
        entry["count"] += 1
        type_status[disc.type][status] += 1
        total += 1
    data = [
        {**status_map.get(status, {"label": STATUS_LABELS[status], "status": status, "count": 0}),
         "share": _pct(status_map.get(status, {}).get("count", 0), total)}
        for status in ("open", "reviewed", "resolved")
    ]
    detail_rows = [
        {
            "label": TYPE_LABELS.get(t, t),
            "open": counts["open"],
            "reviewed": counts["reviewed"],
            "resolved": counts["resolved"],
            "total": sum(counts.values()),
        }
        for t, counts in type_status.items()
    ]
    return _report(
        "review_status",
        "وضعیت بررسی مغایرت‌ها",
        "چند درصد مغایرت‌ها بررسی و بسته شده‌اند و چند مورد باقی مانده است.",
        "doughnut",
        [
            _col("label", "وضعیت", width=20),
            _col("count", "تعداد", "number", 12, "center"),
            _col("share", "سهم", "percent", 12, "center"),
        ],
        data,
        series=[{"key": "count", "label": "تعداد"}],
        summary=f"{data[0]['count']} مورد بررسی‌نشده از {total} مغایرت",
        totals={"total": total, "open": data[0]["count"]},
        table_extra={"title": "تفکیک بر اساس نوع مغایرت", "columns": [
            _col("label", "نوع مغایرت", width=22),
            _col("open", "بررسی نشده", "number", 12, "center"),
            _col("reviewed", "بررسی شده", "number", 12, "center"),
            _col("resolved", "حل شده", "number", 12, "center"),
            _col("total", "جمع", "number", 12, "center"),
        ], "rows": detail_rows},
    )


def report_his_vs_insurance(session: Session, year: int, month=None, doctor_id=None) -> dict:
    runs = _fetch_runs(session, year, month, doctor_id)
    buckets: dict[str, dict] = {}
    for run in runs:
        stats = _run_stats(run)
        for item in stats.get("categories", []):
            key = item.get("category", "unknown")
            entry = buckets.setdefault(
                key,
                {"label": item.get("label", CATEGORY_LABELS.get(key, key)),
                 "his": 0, "insurance": 0, "diff": 0},
            )
            entry["his"] += item.get("his", 0)
            entry["insurance"] += item.get("insurance", 0)
    data = list(buckets.values())
    for entry in data:
        entry["diff"] = entry["his"] - entry["insurance"]
    data.sort(key=lambda e: e["his"] + e["insurance"], reverse=True)
    return _report(
        "his_vs_insurance",
        "مقایسه حجم خدمات HIS و بیمه",
        "تعداد رکوردهای هر دسته در HIS در برابر بیمه؛ اختلاف مثبت یعنی HIS بیشتر ثبت کرده است.",
        "bar",
        [
            _col("label", "دسته خدمت", width=18),
            _col("his", "تعداد HIS", "number", 14, "center"),
            _col("insurance", "تعداد بیمه", "number", 14, "center"),
            _col("diff", "اختلاف", "number", 14, "center"),
        ],
        data,
        series=[
            {"key": "his", "label": "HIS", "color": "#0ea5e9"},
            {"key": "insurance", "label": "بیمه", "color": "#f59e0b"},
        ],
        summary=f"مجموع HIS: {sum(e['his'] for e in data)} | مجموع بیمه: {sum(e['insurance'] for e in data)}",
    )


def report_weekday(session: Session, year: int, month=None, doctor_id=None) -> dict:
    rows = _fetch(session, year, month, doctor_id)
    counts = {day: {"label": day, "his_only": 0, "insurance_only": 0, "duplicate": 0, "total": 0} for day in WEEKDAYS}
    for disc, _run in rows:
        if disc.type not in ("his_only", "insurance_only", "duplicate"):
            continue
        entry = counts.get(disc.weekday)
        if not entry:
            continue
        entry[disc.type] += 1
        entry["total"] += 1
    data = [counts[day] for day in WEEKDAYS]
    peak = max(data, key=lambda e: e["total"]) if data else {"label": "-", "total": 0}
    return _report(
        "weekday",
        "توزیع مغایرت در روزهای هفته",
        "کدام روزهای هفته بیشترین مغایرت را دارند (مناسب برنامه‌ریزی کنترل).",
        "bar",
        [
            _col("label", "روز هفته", width=16),
            _col("his_only", "فقط HIS", "number", 12, "center"),
            _col("insurance_only", "فقط بیمه", "number", 12, "center"),
            _col("duplicate", "تکراری", "number", 12, "center"),
            _col("total", "جمع", "number", 12, "center"),
        ],
        data,
        series=[
            {"key": "his_only", "label": "فقط HIS", "color": "#ef4444"},
            {"key": "insurance_only", "label": "فقط بیمه", "color": "#f59e0b"},
            {"key": "duplicate", "label": "تکراری", "color": "#8b5cf6"},
        ],
        summary=f"بیشترین مغایرت: {peak['label']} با {peak['total']} مورد",
    )


def report_monthly_performance(session: Session, year: int, month=None, doctor_id=None) -> dict:
    runs = _fetch_runs(session, year, month, doctor_id)
    buckets = {
        m: {"label": MONTH_LABELS[m - 1], "runs": 0, "his_rows": 0, "insurance_rows": 0,
            "matched": 0, "mismatch": 0, "duplicate": 0, "match_rate": 0.0}
        for m in range(1, 13)
    }
    for run in runs:
        bucket = buckets.get(run.month)
        if not bucket:
            continue
        stats = _run_stats(run)
        bucket["runs"] += 1
        bucket["his_rows"] += stats.get("his_rows", 0)
        bucket["insurance_rows"] += stats.get("insurance_rows", 0)
        bucket["matched"] += stats.get("matched", 0)
        bucket["mismatch"] += stats.get("his_only", 0) + stats.get("insurance_only", 0)
        bucket["duplicate"] += stats.get("duplicate", 0)
    for bucket in buckets.values():
        denominator = bucket["matched"] + bucket["mismatch"]
        bucket["match_rate"] = _pct(bucket["matched"], denominator)
    data = [buckets[m] for m in range(1, 13)]
    if month:
        data = [buckets[month]]
    return _report(
        "monthly_performance",
        "کارنامه ماهانه مغایرت‌گیری",
        "خلاصه عملکرد هر ماه: تعداد پرونده، حجم داده و نتیجه مغایرت‌گیری.",
        "line",
        [
            _col("label", "ماه", width=16),
            _col("runs", "پرونده", "number", 10, "center"),
            _col("his_rows", "ردیف HIS", "number", 10, "center"),
            _col("insurance_rows", "ردیف بیمه", "number", 10, "center"),
            _col("matched", "مطابق", "number", 10, "center"),
            _col("mismatch", "مغایرت", "number", 10, "center"),
            _col("duplicate", "تکراری", "number", 10, "center"),
            _col("match_rate", "نرخ تطابق", "percent", 12, "center"),
        ],
        data,
        series=[
            {"key": "mismatch", "label": "مغایرت", "color": "#ef4444"},
            {"key": "matched", "label": "مطابق", "color": "#10b981"},
        ],
        summary=f"مجموع پرونده‌های سال: {sum(b['runs'] for b in data)} | مجموع مغایرت: {sum(b['mismatch'] for b in data)}",
    )


def report_financial_loss(session: Session, year: int, month=None, doctor_id=None) -> dict:
    """زیان مالی به تفکیک پزشک بر اساس سهم سازمان ردیف‌های بدون پوشش بیمه."""
    runs = _fetch_runs(session, year, month, doctor_id)
    per_doctor: dict[int, dict] = {}
    for run in runs:
        stats = _run_stats(run)
        financial = stats.get("financial") or {}
        entry = per_doctor.setdefault(
            run.doctor_id or 0,
            {"label": run.doctor_name or "نامشخص", "runs": 0, "his_amount": 0.0, "paid": 0.0,
             "lost": 0.0, "his_only_count": 0, "duplicate_count": 0, "service_count": 0},
        )
        entry["runs"] += 1
        entry["his_amount"] += financial.get("his_organization_share_total", 0) or 0
        entry["paid"] += financial.get("matched_organization_share", 0) or 0
        entry["lost"] += financial.get("lost_organization_share", 0) or 0
        entry["his_only_count"] += stats.get("his_only", 0)
        entry["duplicate_count"] += stats.get("duplicate", 0)
        entry["service_count"] += stats.get("service_only", 0)

    data = sorted(per_doctor.values(), key=lambda e: e["lost"], reverse=True)
    for entry in data:
        entry["recovery_rate"] = _pct(entry["paid"], entry["his_amount"])
        entry["lost"] = round(entry["lost"], 2)
        entry["paid"] = round(entry["paid"], 2)
        entry["his_amount"] = round(entry["his_amount"], 2)
    total_lost = sum(e["lost"] for e in data)
    total_his = sum(e["his_amount"] for e in data)
    total_paid = sum(e["paid"] for e in data)
    return _report(
        "financial_loss",
        "زیان مالی به تفکیک پزشک",
        "سهم سازمانِ ردیف‌هایی که در بیمه ثبت نشده‌اند (یا تکراری/بدون پوشش‌اند) به‌عنوان مبلغ در معرض زیان بیمارستان.",
        "bar",
        [
            _col("label", "پزشک", width=28),
            _col("runs", "پرونده", "number", 10, "center"),
            _col("his_amount", "سهم سازمان HIS (ریال)", "money", 20, "center"),
            _col("paid", "بازیافت‌شده (ریال)", "money", 18, "center"),
            _col("lost", "در معرض زیان (ریال)", "money", 20, "center"),
            _col("recovery_rate", "نرخ بازیافت", "percent", 14, "center"),
            _col("his_only_count", "فقط HIS", "number", 12, "center"),
            _col("duplicate_count", "تکراری", "number", 12, "center"),
        ],
        data,
        series=[
            {"key": "paid", "label": "بازیافت‌شده", "color": "#10b981"},
            {"key": "lost", "label": "در معرض زیان", "color": "#ef4444"},
        ],
        summary=f"مجموع سهم سازمان: {round(total_his):,} ریال | بازیافت: {round(total_paid):,} | زیان: {round(total_lost):,}",
        totals={"lost": round(total_lost, 2), "paid": round(total_paid, 2), "his_amount": round(total_his, 2)},
    )


def report_financial_monthly(session: Session, year: int, month=None, doctor_id=None) -> dict:
    """روند ماهانه سهم سازمان، مبلغ بازیافت‌شده و مبلغ در معرض زیان."""
    runs = _fetch_runs(session, year, month, doctor_id)
    buckets = {
        m: {"label": MONTH_LABELS[m - 1], "month": m, "his_amount": 0.0, "paid": 0.0,
            "lost": 0.0, "recovery_rate": 0.0}
        for m in range(1, 13)
    }
    for run in runs:
        bucket = buckets.get(run.month)
        if not bucket:
            continue
        financial = _run_stats(run).get("financial") or {}
        bucket["his_amount"] += financial.get("his_organization_share_total", 0) or 0
        bucket["paid"] += financial.get("matched_organization_share", 0) or 0
        bucket["lost"] += financial.get("lost_organization_share", 0) or 0
    for bucket in buckets.values():
        bucket["recovery_rate"] = _pct(bucket["paid"], bucket["his_amount"])
        for key in ("his_amount", "paid", "lost"):
            bucket[key] = round(bucket[key], 2)
    data = [buckets[m] for m in range(1, 13)]
    if month:
        data = [buckets[month]]
    return _report(
        "financial_monthly",
        "روند مالی ماهانه",
        "تغییرات ماه‌به‌ماه سهم سازمان، مبلغ بازیافت‌شده و مبلغ در معرض زیان در سال انتخابی.",
        "line",
        [
            _col("label", "ماه", width=14),
            _col("his_amount", "سهم سازمان HIS", "money", 20, "center"),
            _col("paid", "بازیافت‌شده", "money", 18, "center"),
            _col("lost", "در معرض زیان", "money", 20, "center"),
            _col("recovery_rate", "نرخ بازیافت", "percent", 14, "center"),
        ],
        data,
        series=[
            {"key": "paid", "label": "بازیافت‌شده", "color": "#10b981"},
            {"key": "lost", "label": "در معرض زیان", "color": "#ef4444"},
        ],
        summary=f"مجموع زیان سال: {round(sum(b['lost'] for b in data)):,} ریال",
        totals={"lost": round(sum(b["lost"] for b in data), 2)},
    )


def report_financial_details(session: Session, year: int, month=None, doctor_id=None) -> dict:
    """ریز حسابرسی مالی: همه مغایرت‌ها با مبالغ تعرفه، سهم بیمار و سهم سازمان."""
    rows = _fetch(session, year, month, doctor_id)
    type_labels = {
        "his_only": "HIS بدون بیمه (در معرض زیان)",
        "insurance_only": "بیمه بدون HIS",
        "duplicate": "تکراری",
        "service_only": "خدمت بدون پوشش بیمه",
    }
    items = []
    for disc, _run in rows:
        if disc.type not in type_labels:
            continue
        if disc.type == "duplicate" and disc.side != "HIS":
            continue
        items.append(
            {
                "doctor": disc.doctor_name or "نامشخص",
                "patient": disc.patient_name,
                "national_code": disc.national_code,
                "jalali_date": disc.jalali_date,
                "case": type_labels[disc.type],
                "service": disc.his_service or disc.insurance_type,
                "organization_share": float(disc.organization_share or 0),
                "patient_share": float(disc.patient_share or 0),
                "tariff_amount": float(disc.tariff_amount or 0),
                "tracking_code": disc.insurance_tracking_code or disc.tracking_code or "",
            }
        )
    items.sort(key=lambda item: (-item["organization_share"], item["jalali_date"]))
    items = items[:500]
    lost = sum(item["organization_share"] for item in items if item["case"] != "بیمه بدون HIS")
    return _report(
        "financial_details",
        "ریز حسابرسی مالی مغایرت‌ها",
        "فهرست مغایرت‌های دارای اثر مالی با مبلغ تعرفه، سهم بیمار، سهم سازمان و کد رهگیری بیمه.",
        "bar",
        [
            _col("doctor", "پزشک", width=24),
            _col("patient", "بیمار", width=24),
            _col("national_code", "کد ملی", width=14),
            _col("jalali_date", "تاریخ", width=12, align="center"),
            _col("case", "نوع مغایرت", width=24),
            _col("service", "خدمت", width=26),
            _col("tariff_amount", "تعرفه", "money", 16, "center"),
            _col("patient_share", "سهم بیمار", "money", 16, "center"),
            _col("organization_share", "سهم سازمان", "money", 18, "center"),
            _col("tracking_code", "کد رهگیری بیمه", width=18, align="center"),
        ],
        items,
        summary=f"{len(items)} ردیف مالی | جمع سهم سازمان: {round(lost):,} ریال",
        totals={"rows": len(items), "lost": round(lost, 2)},
        label_key="doctor",
    )


REPORT_META = {
    "top_doctors": {"group": "پزشکان", "icon": "stethoscope"},
    "monthly_trend": {"group": "روند زمانی", "icon": "trend"},
    "category_split": {"group": "نوع خدمت", "icon": "pie"},
    "doctor_month_matrix": {"group": "پزشکان", "icon": "grid"},
    "match_rate": {"group": "پزشکان", "icon": "check"},
    "top_patients": {"group": "بیماران", "icon": "user"},
    "review_status": {"group": "بررسی", "icon": "clipboard"},
    "his_vs_insurance": {"group": "نوع خدمت", "icon": "compare"},
    "weekday": {"group": "روند زمانی", "icon": "calendar"},
    "monthly_performance": {"group": "روند زمانی", "icon": "chart"},
    "financial_loss": {"group": "مالی", "icon": "coins"},
    "financial_monthly": {"group": "مالی", "icon": "trend"},
    "financial_details": {"group": "مالی", "icon": "list"},
}

REPORTS = [
    ("top_doctors", report_top_doctors),
    ("monthly_trend", report_monthly_trend),
    ("category_split", report_category_split),
    ("doctor_month_matrix", report_doctor_month_matrix),
    ("match_rate", report_match_rate),
    ("top_patients", report_top_patients),
    ("review_status", report_review_status),
    ("his_vs_insurance", report_his_vs_insurance),
    ("weekday", report_weekday),
    ("monthly_performance", report_monthly_performance),
    ("financial_loss", report_financial_loss),
    ("financial_monthly", report_financial_monthly),
    ("financial_details", report_financial_details),
]

REPORT_INDEX = {key: fn for key, fn in REPORTS}


def build_report(session: Session, key: str, year: int, month: int | None = None,
                 doctor_id: int | None = None, doctor_name: str | None = None) -> dict:
    fn = REPORT_INDEX.get(key)
    if not fn:
        raise KeyError(key)
    report = fn(session, year, month, doctor_id)
    report["period_label"] = _scope_label(year, month, doctor_name)
    report["year"] = year
    report["month"] = month
    report["doctor_id"] = doctor_id
    return report


def reports_catalog() -> list[dict]:
    catalog = []
    for key, fn in REPORTS:
        meta = REPORT_META.get(key, {})
        catalog.append(
            {
                "key": key,
                "title": REPORT_TITLES.get(key, key),
                "description": REPORT_DESCRIPTIONS.get(key, ""),
                "group": meta.get("group", "عمومی"),
                "icon": meta.get("icon", "chart"),
            }
        )
    return catalog


REPORT_TITLES = {
    "top_doctors": "بیشترین مغایرت پزشکان",
    "monthly_trend": "روند ماهانه مغایرت‌ها",
    "category_split": "توزیع مغایرت بر اساس نوع خدمت",
    "doctor_month_matrix": "ماتریس مغایرت پزشک × ماه",
    "match_rate": "نرخ تطابق پزشکان",
    "top_patients": "بیماران با بیشترین مغایرت",
    "review_status": "وضعیت بررسی مغایرت‌ها",
    "his_vs_insurance": "مقایسه حجم خدمات HIS و بیمه",
    "weekday": "توزیع مغایرت در روزهای هفته",
    "monthly_performance": "کارنامه ماهانه مغایرت‌گیری",
    "financial_loss": "زیان مالی به تفکیک پزشک",
    "financial_monthly": "روند مالی ماهانه",
    "financial_details": "ریز حسابرسی مالی مغایرت‌ها",
}

REPORT_DESCRIPTIONS = {
    "top_doctors": "رتبه‌بندی پزشکان بر اساس تعداد مغایرت و نرخ تطابق.",
    "monthly_trend": "تغییرات ماه‌به‌ماه مغایرت‌ها در سال انتخابی.",
    "category_split": "سهم ویزیت، دارو، پاراکلینیک و خدمات از کل مغایرت‌ها.",
    "doctor_month_matrix": "جدول حرارتی مغایرت هر پزشک در هر ماه.",
    "match_rate": "درصد ویزیت‌های کاملاً مطابق برای هر پزشک.",
    "top_patients": "بیماران پرتکرار از نظر مغایرت برای پیگیری پرونده.",
    "review_status": "میزان پیشرفت بررسی و بستن مغایرت‌ها.",
    "his_vs_insurance": "مقایسه حجم ثبت خدمات در HIS و بیمه.",
    "weekday": "توزیع مغایرت‌ها در روزهای هفته.",
    "monthly_performance": "کارنامه عملکرد ماهانه مغایرت‌گیری.",
    "financial_loss": "رتبه‌بندی پزشکان بر اساس مبلغ سهم سازمانِ بدون پوشش بیمه.",
    "financial_monthly": "روند ماهانه مبلغ بازیافت‌شده و مبلغ در معرض زیان.",
    "financial_details": "ریز مغایرت‌های دارای اثر مالی همراه سهم سازمان و کد رهگیری.",
}


# --------------------------------------------------------------------------- #
# داشبورت
# --------------------------------------------------------------------------- #
def dashboard_data(session: Session, year: int | None = None) -> dict:
    if not year:
        year = today_jalali()[0]
    current_month = today_jalali()[1]

    total_doctors = session.execute(
        select(func.count()).select_from(Doctor).where(Doctor.is_active.is_(True))
    ).scalar_one()
    total_users = session.execute(select(func.count()).select_from(User)).scalar_one()

    runs_year = _fetch_runs(session, year)
    runs_month = [r for r in runs_year if r.month == current_month]

    def combine(runs):
        stats_list = [_run_stats(r) for r in runs]
        return {
            "runs": len(runs),
            "his_rows": sum(s.get("his_rows", 0) for s in stats_list),
            "insurance_rows": sum(s.get("insurance_rows", 0) for s in stats_list),
            "matched": sum(s.get("matched", 0) for s in stats_list),
            "his_only": sum(s.get("his_only", 0) for s in stats_list),
            "insurance_only": sum(s.get("insurance_only", 0) for s in stats_list),
            "duplicate": sum(s.get("duplicate", 0) for s in stats_list),
            "his_amount": sum(s.get("his_amount_total", 0) or 0 for s in stats_list),
            "paid_amount": sum(s.get("paid_amount", 0) or 0 for s in stats_list),
            "lost_amount": sum(s.get("lost_amount", 0) or 0 for s in stats_list),
        }

    year_stats = combine(runs_year)
    month_stats = combine(runs_month)
    year_stats["mismatch"] = year_stats["his_only"] + year_stats["insurance_only"]
    month_stats["mismatch"] = month_stats["his_only"] + month_stats["insurance_only"]
    month_stats["match_rate"] = _pct(month_stats["matched"], month_stats["matched"] + month_stats["mismatch"])
    year_stats["match_rate"] = _pct(year_stats["matched"], year_stats["matched"] + year_stats["mismatch"])
    for bucket in (year_stats, month_stats):
        bucket["recovery_rate"] = _pct(bucket["paid_amount"], bucket["his_amount"])

    status_rows = session.execute(
        select(Discrepancy.status, func.count())
        .join(Run, Discrepancy.run_id == Run.id)
        .where(Run.year == year, Discrepancy.type.in_(["his_only", "insurance_only", "duplicate"]))
        .group_by(Discrepancy.status)
    ).all()
    status_counts = {status: count for status, count in status_rows}
    pending = status_counts.get("open", 0)

    recent = session.execute(select(Run).order_by(Run.created_at.desc()).limit(6)).scalars().all()
    recent_runs = [
        {
            "id": run.id,
            "doctor_name": run.doctor_name,
            "period": f"{MONTH_LABELS[run.month - 1]} {run.year}",
            "created_at": run.created_at.strftime("%Y-%m-%d %H:%M") if run.created_at else "",
            "stats": _run_stats(run),
        }
        for run in recent
    ]

    last_backup = session.execute(select(Backup).order_by(Backup.created_at.desc()).limit(1)).scalar_one_or_none()

    trend = report_monthly_trend(session, year)
    top_doctors = report_top_doctors(session, year)
    categories = report_category_split(session, year)
    financial_trend = report_financial_monthly(session, year)

    return {
        "year": year,
        "month": current_month,
        "kpis": {
            "doctors": total_doctors,
            "users": total_users,
            "runs_month": month_stats["runs"],
            "runs_year": year_stats["runs"],
            "mismatch_month": month_stats["mismatch"],
            "mismatch_year": year_stats["mismatch"],
            "match_rate_month": month_stats["match_rate"],
            "match_rate_year": year_stats["match_rate"],
            "duplicates_year": year_stats["duplicate"],
            "his_rows_year": year_stats["his_rows"],
            "insurance_rows_year": year_stats["insurance_rows"],
            "lost_amount_month": round(month_stats["lost_amount"], 2),
            "lost_amount_year": round(year_stats["lost_amount"], 2),
            "paid_amount_year": round(year_stats["paid_amount"], 2),
            "his_amount_year": round(year_stats["his_amount"], 2),
            "recovery_rate_year": year_stats["recovery_rate"],
            "recovery_rate_month": month_stats["recovery_rate"],
            "pending_review": pending,
            "reviewed": status_counts.get("reviewed", 0),
            "resolved": status_counts.get("resolved", 0),
        },
        "recent_runs": recent_runs,
        "last_backup": {
            "filename": last_backup.filename,
            "created_at": last_backup.created_at.strftime("%Y-%m-%d %H:%M") if last_backup.created_at else "",
            "kind": last_backup.kind,
        } if last_backup else None,
        "charts": {
            "trend": {
                "labels": [row["label"] for row in trend["rows"]],
                "his_only": [row["his_only"] for row in trend["rows"]],
                "insurance_only": [row["insurance_only"] for row in trend["rows"]],
                "duplicate": [row["duplicate"] for row in trend["rows"]],
            },
            "top_doctors": {
                "labels": [row["label"] for row in top_doctors["rows"][:7]],
                "his_only": [row["his_only"] for row in top_doctors["rows"][:7]],
                "insurance_only": [row["insurance_only"] for row in top_doctors["rows"][:7]],
            },
            "categories": {
                "labels": [row["label"] for row in categories["rows"]],
                "values": [row["total"] for row in categories["rows"]],
            },
            "financial": {
                "labels": [row["label"] for row in financial_trend["rows"]],
                "paid": [row["paid"] for row in financial_trend["rows"]],
                "lost": [row["lost"] for row in financial_trend["rows"]],
            },
        },
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
