"""سرویس اجرای مغایرت‌گیری: از فایل تا ذخیره در پایگاه داده."""
from __future__ import annotations

import json
import shutil
import time
import uuid
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from .classifier import ServiceClassifier, category_label
from .columns import (
    FIELD_LABELS,
    ColumnMapping,
    DetectionResult,
    ParseError,
    detect_columns,
)
from .config import TEMP_DIR, UPLOAD_DIR
from .excel_reader import read_excel_rows
from .jalali import jalali_long_str, jalali_str, today_jalali
from .models import Discrepancy, Doctor, Run, RunRecord
from .normalize import name_key
from .parsers import ParsedFile, parse_records
from .reconcile import ReconOptions, ReconResult, reconcile

MAX_FILE_BYTES = 30 * 1024 * 1024
ALLOWED_EXTENSIONS = (".xlsx", ".xlsm", ".xls")
TEMP_TTL_SECONDS = 6 * 3600


def save_upload(upload: UploadFile, destination: Path) -> int:
    """ذخیره‌ی فایل بارگذاری‌شده با محدودیت حجم."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    with destination.open("wb") as target:
        while chunk := upload.file.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                target.close()
                destination.unlink(missing_ok=True)
                raise ParseError("حجم فایل بیش از ۳۰ مگابایت است.")
            target.write(chunk)
    if size == 0:
        destination.unlink(missing_ok=True)
        raise ParseError("فایل انتخابی خالی است.")
    return size


def validate_extension(filename: str) -> None:
    if not filename.lower().endswith(ALLOWED_EXTENSIONS):
        raise ParseError(
            "فرمت فایل پشتیبانی نمی‌شود.",
            "فقط فایل‌های Excel با پسوند xlsx یا xls پذیرفته می‌شوند.",
        )


def create_temp_session() -> Path:
    path = TEMP_DIR / uuid.uuid4().hex
    path.mkdir(parents=True, exist_ok=True)
    return path


def cleanup_temp(max_age: int = TEMP_TTL_SECONDS) -> int:
    removed = 0
    now = time.time()
    if not TEMP_DIR.exists():
        return 0
    for item in TEMP_DIR.iterdir():
        try:
            if item.is_dir() and now - item.stat().st_mtime > max_age:
                shutil.rmtree(item, ignore_errors=True)
                removed += 1
        except OSError:
            continue
    return removed


def _apply_override(detection: DetectionResult, override: dict | None) -> DetectionResult:
    if not override:
        return detection
    if override.get("header_row") is not None:
        detection.header_row = int(override["header_row"])
    mapping = dict(detection.mapping)
    for field, column in (override.get("mapping") or {}).items():
        if column in (None, "", "-1", -1):
            mapping.pop(field, None)
            continue
        column = int(column)
        header = ""
        if detection.header_values and column < len(detection.header_values):
            header = str(detection.header_values[column] or "")
        mapping[field] = ColumnMapping(field=field, column=column, header=header, score=100, source="manual")
    detection.mapping = mapping
    return detection


def analyze_files(
    his_path: Path,
    insurance_path: Path,
    *,
    year: int,
    month: int | None,
    doctor: Doctor | None,
    classifier: ServiceClassifier,
    options: ReconOptions,
    his_override: dict | None = None,
    insurance_override: dict | None = None,
    parse_only: bool = False,
    split_doctors: bool = False,
) -> dict:
    """خواندن، تشخیص ستون، تجزیه و مغایرت‌گیری دو فایل.

    در حالت ``split_doctors`` فیلتر پزشک اعمال نمی‌شود تا ردیف‌های همه‌ی
    پزشکان خوانده شوند و در مرحله‌ی بعد به پرونده‌های جداگانه تفکیک شوند.
    """
    his_rows, his_sheet = read_excel_rows(his_path)
    insurance_rows, insurance_sheet = read_excel_rows(insurance_path)

    doctor_names = [doctor.full_name] if doctor else []
    his_detection = detect_columns("his", his_rows, doctor_names, classifier)
    insurance_detection = detect_columns("insurance", insurance_rows, doctor_names, classifier)
    his_detection = _apply_override(his_detection, his_override)
    insurance_detection = _apply_override(insurance_detection, insurance_override)

    for detection in (his_detection, insurance_detection):
        missing = detection.missing_required
        if missing:
            raise ParseError(
                "ستون‌های اصلی فایل شناسایی نشد: " + "، ".join(FIELD_LABELS[f] for f in missing),
                "از بخش «نقشه ستون‌ها» می‌توانید ستون درست را به‌صورت دستی انتخاب کنید.",
            )

    aliases = set() if split_doctors else {
        name_key(alias) for alias in (doctor.alias_set() if doctor else set()) if alias
    }
    date_order = None if options.date_order == "auto" else options.date_order

    his_parsed = parse_records(
        his_rows,
        his_detection,
        source="his",
        classifier=classifier,
        year=year,
        month=month,
        two_part_order=date_order,
        filter_period=options.filter_period,
        doctor_aliases=aliases,
        include_other_doctors=split_doctors or options.include_other_doctors,
        match_mode=options.match_mode,
    )
    insurance_parsed = parse_records(
        insurance_rows,
        insurance_detection,
        source="insurance",
        classifier=classifier,
        year=year,
        month=month,
        two_part_order=None,
        filter_period=options.filter_period,
        match_mode=options.match_mode,
    )

    result = {
        "his": his_parsed,
        "insurance": insurance_parsed,
        "his_detection": his_detection,
        "insurance_detection": insurance_detection,
        "his_sheet": his_sheet,
        "insurance_sheet": insurance_sheet,
        "his_path": his_path,
        "insurance_path": insurance_path,
    }
    if not parse_only:
        recon = reconcile(his_parsed, insurance_parsed, options)
        result["recon"] = recon
    return result


def detection_payload(detection: DetectionResult, parsed: ParsedFile) -> dict:
    payload = detection.to_dict()
    payload["stats"] = parsed.stats
    payload["warnings"] = parsed.warnings + payload["warnings"]
    payload["unknown_services"] = parsed.unknown_services[:40]
    payload["preview"] = parsed.preview
    payload["categories"] = [
        {"key": key, "label": category_label(key), "count": count}
        for key, count in parsed.categories.most_common()
    ]
    return payload


def _unique_path(directory: Path, filename: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    candidate = directory / filename
    if not candidate.exists():
        return candidate
    stem, suffix = candidate.stem, candidate.suffix
    index = 2
    while (directory / f"{stem}_{index}{suffix}").exists():
        index += 1
    return directory / f"{stem}_{index}{suffix}"


def persist_run(
    db: Session,
    *,
    doctor: Doctor | None,
    year: int,
    month: int,
    his_temp: Path,
    insurance_temp: Path,
    his_filename: str,
    insurance_filename: str,
    analysis: dict,
    options: ReconOptions,
    created_by: int | None,
    is_demo: bool = False,
    doctor_name_override: str | None = None,
    extra_warnings: list[str] | None = None,
) -> Run:
    """ذخیره پرونده مغایرت، رکوردهای ورودی و مغایرت‌ها."""
    run_doctor_name = doctor_name_override or (doctor.full_name if doctor else "")
    run = Run(
        doctor_id=doctor.id if doctor else None,
        doctor_name=run_doctor_name,
        year=year,
        month=month,
        his_filename=his_filename,
        insurance_filename=insurance_filename,
        his_sheet=analysis.get("his_sheet", ""),
        insurance_sheet=analysis.get("insurance_sheet", ""),
        options=json.dumps(asdict(options), ensure_ascii=False),
        status="done",
        is_demo=is_demo,
        created_by=created_by,
        created_at=datetime.now(),
    )
    db.add(run)
    db.flush()

    upload_dir = UPLOAD_DIR / f"run_{run.id}"
    his_target = _unique_path(upload_dir, f"his_{Path(his_filename).name}")
    insurance_target = _unique_path(upload_dir, f"insurance_{Path(insurance_filename).name}")
    shutil.copy2(his_temp, his_target)
    shutil.copy2(insurance_temp, insurance_target)

    run.his_path = str(his_target)
    run.insurance_path = str(insurance_target)
    run.his_mapping = json.dumps(
        {f: m.column for f, m in analysis["his_detection"].mapping.items()}, ensure_ascii=False
    )
    run.insurance_mapping = json.dumps(
        {f: m.column for f, m in analysis["insurance_detection"].mapping.items()}, ensure_ascii=False
    )

    recon: ReconResult = analysis["recon"]
    his_parsed: ParsedFile = analysis["his"]
    insurance_parsed: ParsedFile = analysis["insurance"]

    for parsed in (his_parsed, insurance_parsed):
        for record in parsed.records:
            db.add(
                RunRecord(
                    run_id=run.id,
                    source=record.source,
                    row_number=record.row_number,
                    patient_name=record.patient_name,
                    national_code=record.national_code,
                    code_valid=record.code_valid,
                    patient_key=record.patient_key,
                    date=record.date.isoformat() if record.date else "",
                    jalali_date=record.jalali_date,
                    category=record.category,
                    service_text=record.service_text,
                    doctor_name=record.doctor_name,
                    tariff_amount=record.tariff_amount,
                    patient_share=record.patient_share,
                    organization_share=record.organization_share,
                    tracking_code=record.tracking_code,
                    raw=json.dumps(record.raw, ensure_ascii=False),
                )
            )

    for row_type, rows in recon.rows.items():
        for row in rows:
            db.add(
                Discrepancy(
                    run_id=run.id,
                    type=row_type,
                    category=row.get("category", ""),
                    patient_name=row.get("patient_name", ""),
                    national_code=row.get("national_code", ""),
                    date=row.get("date", ""),
                    jalali_date=row.get("jalali_date", ""),
                    weekday=row.get("weekday", ""),
                    doctor_id=doctor.id if doctor else None,
                    doctor_name=row.get("doctor_name") or run_doctor_name,
                    his_service=row.get("his_service", ""),
                    insurance_type=row.get("insurance_type", ""),
                    tariff_amount=row.get("tariff_amount", 0) or 0,
                    patient_share=row.get("patient_share", 0) or 0,
                    organization_share=row.get("organization_share", 0) or 0,
                    tracking_code=row.get("tracking_code", ""),
                    insurance_tracking_code=row.get("insurance_tracking_code", ""),
                    detail=row.get("detail", ""),
                    side=row.get("side", ""),
                    status="open",
                )
            )

    stats = dict(recon.stats)
    stats["executed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    stats["period"] = f"{year}-{month:02d}"
    run.stats = json.dumps(stats, ensure_ascii=False)
    warnings = list(recon.warnings)
    for warning in extra_warnings or []:
        if warning not in warnings:
            warnings.append(warning)
    run.warnings = json.dumps(warnings, ensure_ascii=False)

    db.commit()
    db.refresh(run)
    return run


def run_meta(run: Run, settings: dict | None = None, theme_id: str | None = None) -> dict:
    """اطلاعات تکمیلی برای خروجی اکسل و نمایش."""
    settings = settings or {}
    general = settings.get("general", {})
    try:
        stats = json.loads(run.stats or "{}")
    except json.JSONDecodeError:
        stats = {}
    options = {}
    try:
        options = json.loads(run.options or "{}")
    except json.JSONDecodeError:
        options = {}
    try:
        warnings = json.loads(run.warnings or "[]")
    except json.JSONDecodeError:
        warnings = []
    mode_labels = {
        "strict": "دقیق (دسته خدمت باید یکسان باشد)",
        "lenient": "تقریبی (تطبیق نوع نامشخص با هر دسته)",
        "ignore_category": "بدون توجه به نوع خدمت",
    }
    return {
        "run_id": run.id,
        "hospital_name": general.get("hospital_name", ""),
        "doctor_name": run.doctor_name,
        "period_label": f"{MONTH_NAMES[run.month - 1]} {run.year}",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "created_by": "",
        "his_filename": run.his_filename,
        "insurance_filename": run.insurance_filename,
        "match_mode_label": mode_labels.get(options.get("category_match_mode", "lenient"), ""),
        "warnings": warnings,
        "footer_note": general.get("footer_note", ""),
        "theme_id": theme_id or general.get("theme", "teal"),
        "stats": stats,
    }


MONTH_NAMES = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]


def run_discrepancy_rows(db: Session, run_id: int) -> dict[str, list[dict]]:
    rows: dict[str, list[dict]] = {}
    for item in db.query(Discrepancy).filter(Discrepancy.run_id == run_id).order_by(
        Discrepancy.jalali_date, Discrepancy.id
    ):
        rows.setdefault(item.type, []).append(
            {
                "type": item.type,
                "category": item.category,
                "category_label": category_label(item.category),
                "patient_name": item.patient_name,
                "national_code": item.national_code,
                "jalali_date": item.jalali_date,
                "weekday": item.weekday,
                "doctor_name": item.doctor_name,
                "his_service": item.his_service,
                "insurance_type": item.insurance_type,
                "tariff_amount": float(item.tariff_amount or 0),
                "patient_share": float(item.patient_share or 0),
                "organization_share": float(item.organization_share or 0),
                "tracking_code": item.tracking_code or "",
                "insurance_tracking_code": item.insurance_tracking_code or "",
                "detail": item.detail,
                "side": item.side,
                "status": item.status,
                "id": item.id,
            }
        )
    return rows


def current_period() -> tuple[int, int]:
    year, month, _day = today_jalali()
    return year, month


def format_period(year: int, month: int) -> str:
    return f"{MONTH_NAMES[month - 1]} {year}"


def today_label() -> str:
    from datetime import date

    return jalali_long_str(date.today())


def period_bounds_label(year: int, month: int) -> str:
    from .jalali import jalali_month_bounds

    first, last = jalali_month_bounds(year, month)
    return f"{jalali_str(first)} تا {jalali_str(last)}"
