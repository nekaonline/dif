"""تبدیل مدل‌ها به ساختار JSON برای API."""
from __future__ import annotations

import json
from datetime import datetime

from .classifier import CATEGORIES, CATEGORY_LABELS
from .config import APP_NAME, APP_VERSION
from .jalali import MONTH_NAMES, jalali_long_str, today_jalali
from .models import Backup, Discrepancy, Doctor, Run, User
from .security import PERMISSIONS, ROLE_LABELS
from .themes import THEMES

MONTH_LIST = [{"value": i + 1, "label": name} for i, name in enumerate(MONTH_NAMES)]


def parse_json(value, fallback):
    if not value:
        return fallback
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return fallback


def user_dict(user: User, *, with_permissions: bool = True) -> dict:
    data = {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "role_label": ROLE_LABELS.get(user.role, user.role),
        "is_active": bool(user.is_active),
        "must_change_password": bool(user.must_change_password),
        "phone": user.phone or "",
        "note": user.note or "",
        "created_at": user.created_at.strftime("%Y-%m-%d %H:%M") if user.created_at else "",
        "last_login_at": user.last_login_at.strftime("%Y-%m-%d %H:%M") if user.last_login_at else "",
    }
    if with_permissions:
        from .deps import user_permissions

        data["permissions"] = user_permissions(user)
    return data


def doctor_dict(doctor: Doctor, *, run_count: int | None = None) -> dict:
    data = {
        "id": doctor.id,
        "full_name": doctor.full_name,
        "aliases": doctor.aliases or "",
        "medical_code": doctor.medical_code or "",
        "national_code": doctor.national_code or "",
        "specialty": doctor.specialty or "",
        "department": doctor.department or "",
        "phone": doctor.phone or "",
        "is_active": bool(doctor.is_active),
        "is_demo": bool(doctor.is_demo),
        "notes": doctor.notes or "",
        "created_at": doctor.created_at.strftime("%Y-%m-%d %H:%M") if doctor.created_at else "",
    }
    if run_count is not None:
        data["run_count"] = run_count
    return data


def run_dict(run: Run, *, with_stats: bool = True) -> dict:
    data = {
        "id": run.id,
        "doctor_id": run.doctor_id,
        "doctor_name": run.doctor_name,
        "year": run.year,
        "month": run.month,
        "period_label": f"{MONTH_NAMES[run.month - 1]} {run.year}",
        "his_filename": run.his_filename,
        "insurance_filename": run.insurance_filename,
        "created_at": run.created_at.strftime("%Y-%m-%d %H:%M") if run.created_at else "",
        "created_at_iso": run.created_at.isoformat() if run.created_at else "",
        "status": run.status,
        "is_demo": bool(run.is_demo),
        "warnings": parse_json(run.warnings, []),
        "his_sheet": run.his_sheet,
        "insurance_sheet": run.insurance_sheet,
        "his_mapping": parse_json(run.his_mapping, {}),
        "insurance_mapping": parse_json(run.insurance_mapping, {}),
        "options": parse_json(run.options, {}),
    }
    if with_stats:
        stats = parse_json(run.stats, {})
        data["stats"] = stats
        data["his_only"] = stats.get("his_only", 0)
        data["insurance_only"] = stats.get("insurance_only", 0)
        data["matched"] = stats.get("matched", 0)
        data["duplicate"] = stats.get("duplicate", 0)
        data["match_rate"] = stats.get("match_rate", 0)
        data["mismatch_total"] = stats.get("his_only", 0) + stats.get("insurance_only", 0)
    return data


def discrepancy_dict(item: Discrepancy) -> dict:
    return {
        "id": item.id,
        "run_id": item.run_id,
        "type": item.type,
        "category": item.category,
        "category_label": CATEGORY_LABELS.get(item.category, item.category),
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
        "note": item.note or "",
        "reviewed_at": item.reviewed_at.strftime("%Y-%m-%d %H:%M") if item.reviewed_at else "",
    }


def backup_dict(record: Backup) -> dict:
    return {
        "id": record.id,
        "filename": record.filename,
        "size": record.size,
        "size_label": _size_label(record.size or 0),
        "kind": record.kind,
        "note": record.note or "",
        "created_at": record.created_at.strftime("%Y-%m-%d %H:%M") if record.created_at else "",
    }


def _size_label(size: int) -> str:
    for unit in ("بایت", "کیلوبایت", "مگابایت", "گیگابایت"):
        if size < 1024 or unit == "گیگابایت":
            return f"{size:,.0f} {unit}" if unit == "بایت" else f"{size:,.1f} {unit}"
        size /= 1024
    return f"{size}"


def meta_payload() -> dict:
    year, month, _day = today_jalali()
    return {
        "app_name": APP_NAME,
        "version": APP_VERSION,
        "current_jalali": {"year": year, "month": month, "label": jalali_long_str(datetime.now().date())},
        "months": MONTH_LIST,
        "themes": THEMES,
        "categories": [{"key": key, "label": CATEGORY_LABELS.get(key, key)} for key in CATEGORIES],
        "permissions": [{"key": key, "label": label} for key, label in PERMISSIONS.items()],
        "roles": [{"key": key, "label": label} for key, label in ROLE_LABELS.items()],
    }


def bootstrap_payload(user: User, settings: dict) -> dict:
    from .deps import user_permissions

    return {
        "user": user_dict(user),
        "permissions": user_permissions(user),
        "settings": settings,
        "meta": meta_payload(),
    }
