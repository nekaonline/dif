"""بارگذاری فایل‌ها، اجرای مغایرت‌گیری و مدیریت پرونده‌ها."""
from __future__ import annotations

import json
import shutil
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..classifier import CATEGORY_LABELS, ServiceClassifier
from ..columns import ParseError
from ..doctor_split import UNASSIGNED_DOCTOR, plan_split
from ..config import APP_VERSION, TEMP_DIR
from ..db import get_db, get_settings, load_catalog
from ..deps import audit, get_current_user, require
from ..jalali import today_jalali
from ..learning import apply_service_candidates, collect_service_candidates
from ..models import Discrepancy, Doctor, Run, RunRecord, User
from ..normalize import normalize_text
from ..recon_service import (
    MONTH_NAMES,
    analyze_files,
    create_temp_session,
    detection_payload,
    format_period,
    persist_run,
    run_discrepancy_rows,
    run_meta,
    save_upload,
    validate_extension,
)
from ..reconcile import ReconOptions, reconcile
from ..serializers import discrepancy_dict, doctor_dict, run_dict
from ..xlsx_writer import (
    EXPORT_PARTS,
    PART_LABELS,
    build_financial_rows,
    write_part_workbook,
    write_recon_workbook,
    write_template_workbook,
)

router = APIRouter(prefix="/api", tags=["reconciliation"])

STATUS_LABELS = {"open": "بررسی نشده", "reviewed": "بررسی شد", "resolved": "حل شد"}


class ExecutePayload(BaseModel):
    temp_id: str
    options: dict = {}
    his_override: dict | None = None
    insurance_override: dict | None = None
    split_doctors: bool | None = None


class StatusPayload(BaseModel):
    status: str
    note: str | None = None


class BulkStatusPayload(BaseModel):
    ids: list[int]
    status: str
    note: str | None = None


def _period(year: int, month: int) -> dict:
    return {
        "year": year,
        "month": month,
        "month_label": MONTH_NAMES[month - 1],
        "label": format_period(year, month),
    }


def _merged_options(db: Session, overrides: dict | None) -> ReconOptions:
    settings = get_settings(db)
    comparison = dict(settings.get("comparison", {}))
    comparison.update(overrides or {})
    return ReconOptions.from_dict(comparison)


def _error(exc: ParseError) -> HTTPException:
    detail = exc.message
    if exc.detail:
        detail = f"{detail} {exc.detail}"
    return HTTPException(status_code=422, detail=detail)


def _options_payload(options: ReconOptions) -> dict:
    return {
        "exclude_services": options.exclude_services,
        "category_match_mode": options.category_match_mode,
        "count_duplicates_as_mismatch": options.count_duplicates_as_mismatch,
        "max_per_category_per_day": options.max_per_category_per_day,
        "match_mode": options.match_mode,
        "date_order": options.date_order,
        "include_other_doctors": options.include_other_doctors,
        "filter_period": options.filter_period,
        "auto_learn_services": options.auto_learn_services,
        "auto_create_doctors": options.auto_create_doctors,
    }


def _new_doctor_name(raw_name: str) -> str:
    clean = normalize_text(raw_name)
    if not clean:
        return "پزشک بدون نام"
    if any(word in clean for word in ("دکتر", "کلینیک", "بیمارستان", "مرکز", "درمانگاه", "مطب")):
        return clean
    return f"دکتر {clean}"


def _aggregate_summary(results: list[dict]) -> dict:
    keys = ("his_rows", "insurance_rows", "matched", "his_only", "insurance_only",
            "duplicate", "service_only", "mismatch_total")
    totals = {key: 0 for key in keys}
    money_keys = ("his_amount_total", "paid_amount", "lost_amount",
                  "his_tariff_total", "patient_share_total")
    for stats in results:
        for key in keys:
            totals[key] += int(stats.get(key, 0) or 0)
    for key in money_keys:
        totals[key] = 0.0
    for stats in results:
        financial = stats.get("financial") or {}
        totals["his_amount_total"] += financial.get("his_organization_share_total", 0) or 0
        totals["paid_amount"] += financial.get("matched_organization_share", 0) or 0
        totals["lost_amount"] += financial.get("lost_organization_share", 0) or 0
        totals["his_tariff_total"] += financial.get("his_tariff_total", 0) or 0
        totals["patient_share_total"] += financial.get("his_patient_share_total", 0) or 0
    for key in money_keys:
        totals[key] = round(totals[key], 2)
    denominator = totals["matched"] + totals["his_only"] + totals["insurance_only"]
    totals["match_rate"] = round((totals["matched"] / denominator * 100) if denominator else 0.0, 1)
    totals["recovery_rate"] = round(
        (totals["paid_amount"] / totals["his_amount_total"] * 100) if totals["his_amount_total"] else 0.0, 1
    )
    return totals


def _learn_services(db: Session, analysis: dict, options: ReconOptions,
                    classifier: ServiceClassifier, *, apply: bool = True) -> list[dict]:
    """خدمات جدید قابل یادگیری را برمی‌گرداند و در صورت apply، به کاتالوگ اضافه می‌کند."""
    if not options.auto_learn_services:
        return []
    candidates = collect_service_candidates([analysis.get("his"), analysis.get("insurance")], classifier)
    if not apply:
        return candidates
    added = apply_service_candidates(db, candidates)
    added_keys = {item.normalized for item in added}
    return [candidate for candidate in candidates if candidate["normalized"] in added_keys]


@router.post("/recon/preview")
def preview(
    request: Request,
    his_file: UploadFile | None = File(None),
    insurance_file: UploadFile | None = File(None),
    doctor_id: int = Form(0),
    year: int = Form(...),
    month: int = Form(...),
    options: str = Form("{}"),
    mappings: str = Form("{}"),
    temp_id: str = Form(""),
    split_doctors: int | None = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(require("recon.run")),
):
    if not 1300 <= year <= 1500:
        raise HTTPException(status_code=400, detail="سال شمسی نامعتبر است.")
    if not 1 <= month <= 12:
        raise HTTPException(status_code=400, detail="ماه شمسی نامعتبر است.")

    try:
        extra_options = json.loads(options or "{}")
        if not isinstance(extra_options, dict):
            raise ValueError
    except (json.JSONDecodeError, ValueError):
        raise HTTPException(status_code=400, detail="تنظیمات اجرای ارسالی نامعتبر است.") from None

    try:
        mapping_payload = json.loads(mappings or "{}")
        if not isinstance(mapping_payload, dict):
            mapping_payload = {}
    except (json.JSONDecodeError, ValueError):
        mapping_payload = {}

    # بازاستفاده از فایل‌های بارگذاری‌شده قبلی (تحلیل مجدد با نقشه ستون‌ها)
    existing_meta = None
    if temp_id:
        candidate = TEMP_DIR / temp_id
        meta_file = candidate / "meta.json"
        if not candidate.exists() or not meta_file.exists():
            raise HTTPException(status_code=410, detail="زمان این بارگذاری به پایان رسیده است؛ فایل‌ها را دوباره بارگذاری کنید.")
        existing_meta = json.loads(meta_file.read_text(encoding="utf-8"))
        if existing_meta.get("created_by") != user.id and user.role != "admin":
            raise HTTPException(status_code=403, detail="این بارگذاری متعلق به کاربر دیگری است.")

    if split_doctors is None:
        split = bool(existing_meta and existing_meta.get("split_doctors"))
    else:
        split = bool(split_doctors)
    doctor = None
    if not split:
        doctor = db.get(Doctor, doctor_id)
        if not doctor:
            raise HTTPException(status_code=404, detail="پزشک انتخاب‌شده پیدا نشد.")

    recon_options = _merged_options(db, extra_options)
    settings = get_settings(db)
    classifier = ServiceClassifier(
        load_catalog(db),
        fuzzy_threshold=float(settings.get("catalog", {}).get("fuzzy_threshold", 0.9) or 0.9),
    )

    if existing_meta:
        temp_dir = TEMP_DIR / temp_id
        his_path = next(iter(sorted(temp_dir.glob("his_*"))), None)
        insurance_path = next(iter(sorted(temp_dir.glob("insurance_*"))), None)
        if not his_path or not insurance_path:
            raise HTTPException(status_code=410, detail="فایل‌های بارگذاری‌شده پیدا نشد؛ دوباره تلاش کنید.")
        his_filename = existing_meta.get("his_filename", his_path.name)
        insurance_filename = existing_meta.get("insurance_filename", insurance_path.name)
    else:
        if not his_file or not insurance_file:
            raise HTTPException(status_code=400, detail="هر دو فایل HIS و بیمه را انتخاب کنید.")
        validate_extension(his_file.filename or "")
        validate_extension(insurance_file.filename or "")
        temp_dir = create_temp_session()
        his_path = temp_dir / f"his_{Path(his_file.filename or 'his.xlsx').name}"
        insurance_path = temp_dir / f"insurance_{Path(insurance_file.filename or 'insurance.xlsx').name}"
        his_filename = his_file.filename
        insurance_filename = insurance_file.filename

    try:
        if not existing_meta:
            save_upload(his_file, his_path)
            save_upload(insurance_file, insurance_path)
        analysis = analyze_files(
            his_path,
            insurance_path,
            year=year,
            month=month,
            doctor=doctor,
            classifier=classifier,
            options=recon_options,
            his_override=mapping_payload.get("his"),
            insurance_override=mapping_payload.get("insurance"),
            parse_only=split,
            split_doctors=split,
        )
        if split and "doctor_name" not in analysis["his_detection"].mapping:
            raise ParseError(
                "ستون «نام پزشک» در فایل HIS شناسایی نشد.",
                "برای تفکیک خودکار چند پزشک، ستون نام پزشک لازم است؛ از «نقشه ستون‌ها» آن را مشخص کنید یا حالت تک‌پزشک را انتخاب کنید.",
            )
    except ParseError as exc:
        if existing_meta:
            raise _error(exc) from None
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise _error(exc) from None
    except Exception as exc:  # noqa: BLE001
        if existing_meta:
            raise HTTPException(status_code=500, detail=f"خطای غیرمنتظره در پردازش فایل: {exc}") from exc
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"خطای غیرمنتظره در پردازش فایل: {exc}") from exc

    meta = {
        "doctor_id": doctor.id if doctor else 0,
        "split_doctors": split,
        "year": year,
        "month": month,
        "his_filename": his_filename,
        "insurance_filename": insurance_filename,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "created_by": user.id,
    }
    (temp_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    if split:
        plan = plan_split(analysis["his"], analysis["insurance"], db.execute(select(Doctor)).scalars().all())
        if not plan.buckets and not (plan.unassigned or plan.ambiguous):
            if not existing_meta:
                shutil.rmtree(temp_dir, ignore_errors=True)
            raise HTTPException(status_code=422, detail="هیچ ردیف معتبری در فایل‌ها برای تفکیک بین پزشکان پیدا نشد.")
        doctor_payloads = []
        stats_list = []
        for bucket in plan.buckets:
            group = dict(analysis)
            group["his"] = replace(analysis["his"], records=bucket.records)
            group["insurance"] = replace(analysis["insurance"], records=bucket.insurance)
            group["recon"] = reconcile(group["his"], group["insurance"], recon_options)
            stats_list.append(group["recon"].stats)
            doctor_payloads.append({**bucket.to_dict(), "summary": group["recon"].stats})
        if plan.unassigned or plan.ambiguous:
            group = dict(analysis)
            group["his"] = replace(analysis["his"], records=[])
            group["insurance"] = replace(analysis["insurance"], records=plan.unassigned + plan.ambiguous)
            group["recon"] = reconcile(group["his"], group["insurance"], recon_options)
            stats_list.append(group["recon"].stats)
        learned = _learn_services(db, analysis, recon_options, classifier, apply=False)
        total_summary = _aggregate_summary(stats_list)
        total_summary.update({
            "doctors": len(plan.buckets),
            "new_doctors": len(plan.new_doctors),
            "unassigned_insurance": len(plan.unassigned),
            "ambiguous_insurance": len(plan.ambiguous),
        })
        warnings = list(plan.warnings)
        if learned:
            warnings.append(
                f"{len(learned)} خدمت جدید در فایل‌ها شناسایی شد و با «ثبت نهایی» به کاتالوگ اضافه می‌شود: "
                + "، ".join(item["name"] for item in learned[:5])
                + (" و ..." if len(learned) > 5 else "")
            )
        unknown_services = sorted(set(
            list(analysis["his"].unknown_services or []) + list(analysis["insurance"].unknown_services or [])
        ))[:100]
        return {
            "temp_id": temp_dir.name,
            "split_doctors": True,
            "doctor": None,
            "period": _period(year, month),
            "his": {**detection_payload(analysis["his_detection"], analysis["his"]), "sheet": analysis["his_sheet"]},
            "insurance": {**detection_payload(analysis["insurance_detection"], analysis["insurance"]), "sheet": analysis["insurance_sheet"]},
            "summary": total_summary,
            "doctors": doctor_payloads,
            "unassigned": {"count": len(plan.unassigned), "ambiguous": len(plan.ambiguous)},
            "learned_services": learned,
            "learned_count": len(learned),
            "unknown_services": unknown_services,
            "warnings": warnings,
            "options": _options_payload(recon_options),
            "date_orders": {
                "his": analysis["his_detection"].date_order,
                "insurance": analysis["insurance_detection"].date_order,
            },
        }

    recon = analysis["recon"]
    learned = _learn_services(db, analysis, recon_options, classifier, apply=False)
    warnings = list(recon.warnings)
    if learned:
        warnings.append(
            f"{len(learned)} خدمت جدید در فایل‌ها شناسایی شد و به کاتالوگ اضافه می‌شود: "
            + "، ".join(item["name"] for item in learned[:5])
            + (" و ..." if len(learned) > 5 else "")
        )
    return {
        "temp_id": temp_dir.name,
        "split_doctors": False,
        "doctor": doctor_dict(doctor),
        "period": _period(year, month),
        "his": {**detection_payload(analysis["his_detection"], analysis["his"]), "sheet": analysis["his_sheet"]},
        "insurance": {**detection_payload(analysis["insurance_detection"], analysis["insurance"]), "sheet": analysis["insurance_sheet"]},
        "summary": recon.stats,
        "warnings": warnings,
        "unknown_values": recon.unknown_values,
        "learned_services": learned,
        "learned_count": len(learned),
        "options": _options_payload(recon_options),
        "date_orders": {
            "his": analysis["his_detection"].date_order,
            "insurance": analysis["insurance_detection"].date_order,
        },
    }


@router.post("/recon/execute")
def execute(payload: ExecutePayload, request: Request, db: Session = Depends(get_db),
            user: User = Depends(require("recon.run"))):
    temp_dir = TEMP_DIR / payload.temp_id
    meta_path = temp_dir / "meta.json"
    if not temp_dir.exists() or not meta_path.exists():
        raise HTTPException(status_code=410, detail="زمان این بارگذاری به پایان رسیده است؛ فایل‌ها را دوباره بارگذاری کنید.")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if meta.get("created_by") != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="این بارگذاری متعلق به کاربر دیگری است.")
    his_path = next(iter(sorted(temp_dir.glob("his_*"))), None)
    insurance_path = next(iter(sorted(temp_dir.glob("insurance_*"))), None)
    if not his_path or not insurance_path:
        raise HTTPException(status_code=410, detail="فایل‌های بارگذاری‌شده پیدا نشد؛ دوباره تلاش کنید.")

    split = bool(meta.get("split_doctors")) or bool(payload.split_doctors)
    doctor = None
    if not split:
        doctor = db.get(Doctor, meta.get("doctor_id"))
        if not doctor:
            raise HTTPException(status_code=404, detail="پزشک پیدا نشد.")

    recon_options = _merged_options(db, payload.options)
    settings = get_settings(db)
    classifier = ServiceClassifier(
        load_catalog(db),
        fuzzy_threshold=float(settings.get("catalog", {}).get("fuzzy_threshold", 0.9) or 0.9),
    )
    try:
        analysis = analyze_files(
            his_path,
            insurance_path,
            year=int(meta["year"]),
            month=int(meta["month"]),
            doctor=doctor,
            classifier=classifier,
            options=recon_options,
            his_override=payload.his_override,
            insurance_override=payload.insurance_override,
            parse_only=split,
            split_doctors=split,
        )
        if split and "doctor_name" not in analysis["his_detection"].mapping:
            raise ParseError(
                "ستون «نام پزشک» در فایل HIS شناسایی نشد.",
                "برای تفکیک خودکار چند پزشک، ستون نام پزشک لازم است.",
            )
    except ParseError as exc:
        raise _error(exc) from None

    if split:
        try:
            return _execute_split(
                db, payload=payload, request=request, user=user, meta=meta,
                his_path=his_path, insurance_path=insurance_path,
                analysis=analysis, options=recon_options, classifier=classifier,
            )
        except ParseError as exc:
            raise _error(exc) from None
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            raise HTTPException(status_code=500, detail=f"ذخیره پرونده‌ها با خطا مواجه شد: {exc}") from exc

    try:
        learned = _learn_services(db, analysis, recon_options, classifier)
        run = persist_run(
            db,
            doctor=doctor,
            year=int(meta["year"]),
            month=int(meta["month"]),
            his_temp=his_path,
            insurance_temp=insurance_path,
            his_filename=meta["his_filename"],
            insurance_filename=meta["insurance_filename"],
            analysis=analysis,
            options=recon_options,
            created_by=user.id,
            extra_warnings=(
                [f"{len(learned)} خدمت جدید به کاتالوگ اضافه شد."] if learned else None
            ),
        )
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=500, detail=f"ذخیره پرونده با خطا مواجه شد: {exc}") from exc

    audit(
        db, user, "run_reconciliation", "run", run.id,
        f"مغایرت‌گیری {run.doctor_name} — {format_period(run.year, run.month)} | "
        f"مغایرت: {analysis['recon'].stats.get('his_only', 0) + analysis['recon'].stats.get('insurance_only', 0)}",
        request,
    )
    if learned:
        audit(
            db, user, "learn_services", "catalog", "",
            "یادگیری خودکار خدمات: " + "، ".join(item["name"] for item in learned[:20]),
            request,
        )
    db.commit()
    shutil.rmtree(temp_dir, ignore_errors=True)

    return {
        "run": run_dict(run),
        "summary": analysis["recon"].stats,
        "warnings": json.loads(run.warnings or "[]"),
        "unknown_values": analysis["recon"].unknown_values,
        "learned_services": learned,
        "learned_count": len(learned),
        "message": "مغایرت‌گیری با موفقیت انجام و در پایگاه داده ذخیره شد.",
    }


def _execute_split(
    db: Session,
    *,
    payload: ExecutePayload,
    request: Request,
    user: User,
    meta: dict,
    his_path: Path,
    insurance_path: Path,
    analysis: dict,
    options: ReconOptions,
    classifier: ServiceClassifier,
) -> dict:
    """ساخت یک پرونده برای هر پزشک موجود در فایل و یک پرونده برای ردیف‌های بی‌پزشک."""
    year, month = int(meta["year"]), int(meta["month"])
    doctors = db.execute(select(Doctor)).scalars().all()
    plan = plan_split(analysis["his"], analysis["insurance"], doctors)
    if not plan.buckets and not (plan.unassigned or plan.ambiguous):
        raise ParseError("هیچ ردیف معتبری برای تفکیک بین پزشکان پیدا نشد.")

    learned = _learn_services(db, analysis, options, classifier)
    runs: list[dict] = []
    created_doctors: list[str] = []
    skipped: list[str] = []

    def store(bucket_records: list, bucket_insurance: list, doctor: Doctor | None,
              override: str | None, warnings: list[str]) -> dict:
        group = dict(analysis)
        group["his"] = replace(analysis["his"], records=bucket_records)
        group["insurance"] = replace(analysis["insurance"], records=bucket_insurance)
        group["recon"] = reconcile(group["his"], group["insurance"], options)
        run = persist_run(
            db,
            doctor=doctor,
            year=year,
            month=month,
            his_temp=his_path,
            insurance_temp=insurance_path,
            his_filename=meta["his_filename"],
            insurance_filename=meta["insurance_filename"],
            analysis=group,
            options=options,
            created_by=user.id,
            doctor_name_override=override,
            extra_warnings=warnings,
        )
        audit(
            db, user, "run_reconciliation", "run", run.id,
            f"تفکیک خودکار — {run.doctor_name} — {format_period(year, month)} | "
            f"HIS: {len(bucket_records)} | بیمه: {len(bucket_insurance)}",
            request,
        )
        return {
            "run": run_dict(run),
            "summary": group["recon"].stats,
            "his_rows": len(bucket_records),
            "insurance_rows": len(bucket_insurance),
        }

    for bucket in plan.buckets:
        created = False
        if bucket.doctor is None and bucket.can_create and options.auto_create_doctors:
            bucket.doctor = Doctor(
                full_name=_new_doctor_name(bucket.raw_name),
                aliases=bucket.raw_name,
                notes="ایجاد خودکار هنگام تفکیک فایل چندپزشکی",
                is_active=True,
            )
            db.add(bucket.doctor)
            db.flush()
            created = True
            created_doctors.append(bucket.doctor.full_name)
        warnings = []
        if created:
            warnings.append(f"پزشک «{bucket.doctor.full_name}» به‌طور خودکار از فایل ساخته شد.")
        elif bucket.doctor is None and bucket.can_create:
            skipped.append(bucket.raw_name)
            warnings.append(
                "این پزشک در سیستم ثبت نشده و ساخت خودکار پزشک خاموش است؛ "
                "پرونده بدون اتصال به پزشک ثبت شد تا ردیف‌ها از دست نروند."
            )
        elif not bucket.can_create:
            warnings.append("نام پزشک در ردیف‌های این پرونده مشخص نبود؛ پرونده بدون پزشک ثبت شد.")

        runs.append(store(bucket.records, bucket.insurance, bucket.doctor,
                          None if bucket.doctor else bucket.display_name, warnings))

    unassigned_records = plan.unassigned + plan.ambiguous
    if unassigned_records:
        warnings = []
        if plan.unassigned:
            warnings.append(f"{len(plan.unassigned)} ردیف بیمه به هیچ پزشکی تخصیص نیافت.")
        if plan.ambiguous:
            warnings.append(f"{len(plan.ambiguous)} ردیف بیمه بین چند پزشک مشترک بود و قابل تخصیص قطعی نبود.")
        runs.append(store([], unassigned_records, None, UNASSIGNED_DOCTOR, warnings))

    if not runs:
        raise HTTPException(status_code=422, detail="هیچ پرونده‌ای ساخته نشد؛ فایل‌ها ردیف معتبری نداشتند.")

    if created_doctors:
        audit(
            db, user, "auto_create_doctors", "doctor", "",
            "پزشکان ساخته‌شده در تفکیک خودکار: " + "، ".join(created_doctors),
            request,
        )
    if learned:
        audit(
            db, user, "learn_services", "catalog", "",
            "یادگیری خودکار خدمات در تفکیک: " + "، ".join(item["name"] for item in learned[:20]),
            request,
        )
    db.commit()
    shutil.rmtree(TEMP_DIR / payload.temp_id, ignore_errors=True)

    warnings = list(plan.warnings)
    if skipped:
        warnings.append(
            "این پزشکان در سیستم ثبت نشدند (ساخت خودکار خاموش بود) و پرونده‌شان بدون اتصال به پزشک ذخیره شد: "
            + "، ".join(skipped[:10])
        )
    if learned:
        warnings.append(f"{len(learned)} خدمت جدید به کاتالوگ اضافه شد.")

    return {
        "split_doctors": True,
        "runs": runs,
        "summary": _aggregate_summary([item["summary"] for item in runs]),
        "created_doctors": created_doctors,
        "learned_services": learned,
        "learned_count": len(learned),
        "skipped_doctors": skipped,
        "warnings": warnings,
        "message": f"{len(runs)} پرونده مغایرت برای پزشکان فایل ساخته و ذخیره شد.",
    }


@router.get("/runs/facets")
def run_facets(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    years = [row[0] for row in db.execute(select(Run.year).distinct().order_by(Run.year.desc())).all()]
    doctors = [
        {"id": row[0], "name": row[1]}
        for row in db.execute(
            select(Run.doctor_id, Run.doctor_name).where(Run.doctor_id.is_not(None)).distinct().order_by(Run.doctor_name)
        ).all()
    ]
    return {"years": years or [today_jalali()[0]], "doctors": doctors}


@router.get("/runs")
def list_runs(
    q: str = "",
    year: int | None = None,
    month: int | None = None,
    doctor_id: int | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    _user: User = Depends(require("recon.view")),
):
    stmt = select(Run)
    if year:
        stmt = stmt.where(Run.year == year)
    if month:
        stmt = stmt.where(Run.month == month)
    if doctor_id:
        stmt = stmt.where(Run.doctor_id == doctor_id)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Run.doctor_name.ilike(like), Run.his_filename.ilike(like)))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    stmt = stmt.order_by(Run.created_at.desc(), Run.id.desc())
    page = max(1, page)
    page_size = max(1, min(page_size, 200))
    runs = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {
        "items": [run_dict(run) for run in runs],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, (total + page_size - 1) // page_size),
    }


@router.get("/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db), _user: User = Depends(require("recon.view"))):
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="پرونده مغایرت پیدا نشد.")
    type_counts = dict(
        db.execute(
            select(Discrepancy.type, func.count()).where(Discrepancy.run_id == run_id).group_by(Discrepancy.type)
        ).all()
    )
    status_counts = dict(
        db.execute(
            select(Discrepancy.status, func.count())
            .where(Discrepancy.run_id == run_id, Discrepancy.type.in_(["his_only", "insurance_only", "duplicate"]))
            .group_by(Discrepancy.status)
        ).all()
    )
    data = run_dict(run)
    data["type_counts"] = {
        key: {
            "count": type_counts.get(key, 0),
            "label": {
                "his_only": "فقط HIS",
                "insurance_only": "فقط بیمه",
                "matched": "مطابق",
                "duplicate": "تکراری",
                "service_only": "خدمات HIS",
                "insurance_service_only": "خدمات بیمه",
            }.get(key, key),
        }
        for key in ("his_only", "insurance_only", "matched", "duplicate", "service_only")
    }
    data["status_counts"] = {status: status_counts.get(status, 0) for status in ("open", "reviewed", "resolved")}
    data["status_labels"] = STATUS_LABELS
    data["files"] = {
        "his": bool(run.his_path and Path(run.his_path).exists()),
        "insurance": bool(run.insurance_path and Path(run.insurance_path).exists()),
    }
    data["can_export"] = True
    return data


@router.get("/runs/{run_id}/discrepancies")
def run_discrepancies(
    run_id: int,
    type: str = "mismatch",
    status: str = "",
    q: str = "",
    page: int = 1,
    page_size: int = 50,
    db: Session = Depends(get_db),
    _user: User = Depends(require("recon.view")),
):
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="پرونده پیدا نشد.")
    stmt = select(Discrepancy).where(Discrepancy.run_id == run_id)
    if type == "mismatch":
        stmt = stmt.where(Discrepancy.type.in_(["his_only", "insurance_only", "duplicate"]))
    elif type and type != "all":
        stmt = stmt.where(Discrepancy.type == type)
    if status:
        stmt = stmt.where(Discrepancy.status == status)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Discrepancy.patient_name.ilike(like),
                Discrepancy.national_code.ilike(like),
                Discrepancy.his_service.ilike(like),
                Discrepancy.insurance_type.ilike(like),
            )
        )
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    page = max(1, page)
    page_size = max(1, min(page_size, 500))
    items = db.execute(
        stmt.order_by(Discrepancy.jalali_date, Discrepancy.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    status_counts = dict(
        db.execute(
            select(Discrepancy.status, func.count())
            .where(Discrepancy.run_id == run_id, Discrepancy.type.in_(["his_only", "insurance_only", "duplicate"]))
            .group_by(Discrepancy.status)
        ).all()
    )
    return {
        "items": [discrepancy_dict(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, (total + page_size - 1) // page_size),
        "status_counts": {status_key: status_counts.get(status_key, 0) for status_key in ("open", "reviewed", "resolved")},
        "type_counts": {
            key: db.execute(
                select(func.count()).where(Discrepancy.run_id == run_id, Discrepancy.type == key)
            ).scalar_one()
            for key in ("his_only", "insurance_only", "matched", "duplicate", "service_only")
        },
    }


@router.get("/runs/{run_id}/records")
def run_records(run_id: int, source: str = "his", page: int = 1, page_size: int = 100,
                db: Session = Depends(get_db), _user: User = Depends(require("recon.view"))):
    if source not in ("his", "insurance"):
        raise HTTPException(status_code=400, detail="منبع نامعتبر است.")
    stmt = select(RunRecord).where(RunRecord.run_id == run_id, RunRecord.source == source)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    page = max(1, page)
    page_size = max(1, min(page_size, 500))
    items = db.execute(
        stmt.order_by(RunRecord.row_number).offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    return {
        "items": [
            {
                "id": item.id,
                "row_number": item.row_number,
                "patient_name": item.patient_name,
                "national_code": item.national_code,
                "jalali_date": item.jalali_date,
                "category": item.category,
                "category_label": CATEGORY_LABELS.get(item.category, item.category),
                "service_text": item.service_text,
                "doctor_name": item.doctor_name,
                "tariff_amount": float(item.tariff_amount or 0),
                "patient_share": float(item.patient_share or 0),
                "organization_share": float(item.organization_share or 0),
                "tracking_code": item.tracking_code or "",
                "raw": json.loads(item.raw or "{}"),
            }
            for item in items
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/runs/{run_id}/export")
def export_run(run_id: int, part: str | None = None, db: Session = Depends(get_db),
               user: User = Depends(require("reports.export"))):
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="پرونده پیدا نشد.")
    if part is not None and part not in EXPORT_PARTS:
        raise HTTPException(status_code=400, detail="نوع خروجی نامعتبر است.")
    settings = get_settings(db)
    rows = run_discrepancy_rows(db, run_id)
    meta = run_meta(run, settings)
    creator = db.get(User, run.created_by) if run.created_by else None
    meta["created_by"] = creator.full_name if creator else ""
    stamp = datetime.now().strftime('%Y%m%d%H%M%S')
    if part:
        path = TEMP_DIR / f"export_run_{run_id}_{part}_{stamp}.xlsx"
        part_rows = build_financial_rows(rows) if part == "financial" else rows.get(part, [])
        write_part_workbook(path, meta, part, part_rows)
        filename = f"moghayerat_{run.year}_{run.month:02d}_{part}_{run.id}.xlsx"
        display = f"{PART_LABELS[part]}_{_safe_name(run.doctor_name)}_{run.year}_{run.month:02d}.xlsx"
        detail = f"دریافت خروجی «{PART_LABELS[part]}»"
    else:
        result = {"rows": rows, "stats": json.loads(run.stats or "{}")}
        path = TEMP_DIR / f"export_run_{run_id}_{stamp}.xlsx"
        write_recon_workbook(path, meta, result)
        filename = f"moghayerat_{run.year}_{run.month:02d}_{run.id}.xlsx"
        display = f"مغایرت_{_safe_name(run.doctor_name)}_{run.year}_{run.month:02d}.xlsx"
        detail = "دریافت خروجی اکسل مغایرت"
    audit(db, user, "export_run", "run", run_id, detail, None)
    db.commit()
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=filename,
        headers={"Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(display)}"},
        background=_cleanup_background(path),
    )


def _safe_name(value: str) -> str:
    return "".join(ch for ch in (value or "پزشک") if ch not in '\\/:*?"<>|').replace(" ", "_")


def _cleanup_background(path: Path):
    from starlette.background import BackgroundTask

    return BackgroundTask(lambda: path.unlink(missing_ok=True))


@router.get("/runs/{run_id}/files/{side}")
def download_source(run_id: int, side: str, db: Session = Depends(get_db),
                    _user: User = Depends(require("recon.view"))):
    if side not in ("his", "insurance"):
        raise HTTPException(status_code=400, detail="نوع فایل نامعتبر است.")
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="پرونده پیدا نشد.")
    path = Path(getattr(run, f"{side}_path") or "")
    if not path.exists():
        raise HTTPException(status_code=404, detail="فایل اصلی در دسترس نیست (احتمالاً حذف شده است).")
    filename = getattr(run, f"{side}_filename") or path.name
    return FileResponse(path, filename=filename)


@router.delete("/runs/{run_id}")
def delete_run(run_id: int, request: Request, db: Session = Depends(get_db),
               user: User = Depends(require("recon.delete"))):
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="پرونده پیدا نشد.")
    label = f"{run.doctor_name} — {format_period(run.year, run.month)}"
    upload_dir = Path(run.his_path).parent if run.his_path else None
    db.delete(run)
    db.commit()
    if upload_dir and upload_dir.exists() and upload_dir.name.startswith("run_"):
        shutil.rmtree(upload_dir, ignore_errors=True)
    audit(db, user, "delete_run", "run", run_id, f"حذف پرونده {label}", request)
    db.commit()
    return {"message": "پرونده مغایرت حذف شد."}


@router.patch("/discrepancies/{item_id}")
def update_discrepancy(item_id: int, payload: StatusPayload, request: Request,
                       db: Session = Depends(get_db), user: User = Depends(require("discrepancy.update"))):
    item = db.get(Discrepancy, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="مغایرت پیدا نشد.")
    if payload.status not in ("open", "reviewed", "resolved"):
        raise HTTPException(status_code=400, detail="وضعیت نامعتبر است.")
    item.status = payload.status
    item.reviewed_by = user.id
    item.reviewed_at = datetime.now()
    if payload.note is not None:
        item.note = payload.note.strip()[:2000]
    db.commit()
    audit(db, user, "update_discrepancy", "discrepancy", item_id, f"وضعیت: {STATUS_LABELS[payload.status]}", request)
    db.commit()
    return {"item": discrepancy_dict(item), "message": "وضعیت بررسی ذخیره شد."}


@router.post("/discrepancies/bulk-status")
def bulk_status(payload: BulkStatusPayload, request: Request, db: Session = Depends(get_db),
                user: User = Depends(require("discrepancy.update"))):
    if payload.status not in ("open", "reviewed", "resolved"):
        raise HTTPException(status_code=400, detail="وضعیت نامعتبر است.")
    if not payload.ids:
        raise HTTPException(status_code=400, detail="هیچ موردی انتخاب نشده است.")
    updated = 0
    for item in db.execute(select(Discrepancy).where(Discrepancy.id.in_(payload.ids))).scalars():
        item.status = payload.status
        item.reviewed_by = user.id
        item.reviewed_at = datetime.now()
        if payload.note is not None:
            item.note = payload.note.strip()[:2000]
        updated += 1
    db.commit()
    audit(db, user, "bulk_discrepancy_status", "discrepancy", "", f"{updated} مورد → {STATUS_LABELS[payload.status]}", request)
    db.commit()
    return {"updated": updated, "message": f"وضعیت {updated} مورد تغییر کرد."}


@router.get("/templates/{kind}")
def download_template(kind: str, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    if kind not in ("his", "insurance"):
        raise HTTPException(status_code=400, detail="نوع قالب نامعتبر است.")
    settings = get_settings(db)
    theme = settings.get("general", {}).get("theme", "teal")
    content = write_template_workbook(kind, theme)
    filename = f"template_{kind}.xlsx"
    display = "قالب_فایل_HIS.xlsx" if kind == "his" else "قالب_فایل_بیمه.xlsx"
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(display)}"},
    )
