"""اطلاعات عمومی برنامه (بدون نیاز به ورود) و سلامت سرویس."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from datetime import date

from ..config import APP_NAME, APP_VERSION
from ..db import get_db, get_settings
from ..jalali import jalali_long_str, today_jalali
from ..models import User
from ..security import PERMISSIONS, ROLE_LABELS
from ..serializers import MONTH_LIST
from ..themes import THEMES

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/meta")
def meta(db: Session = Depends(get_db)):
    settings = get_settings(db)
    general = settings.get("general", {})
    year, month, day = today_jalali()
    has_users = db.execute(select(func.count()).select_from(User)).scalar_one() > 0
    return {
        "app_name": APP_NAME,
        "version": APP_VERSION,
        "hospital_name": general.get("hospital_name", ""),
        "organization": general.get("organization", ""),
        "theme": general.get("theme", "teal"),
        "themes": THEMES,
        "months": MONTH_LIST,
        "current_jalali": {"year": year, "month": month, "day": day, "label": jalali_long_str(date.today())},
        "has_users": has_users,
        "roles": [{"key": key, "label": label} for key, label in ROLE_LABELS.items()],
        "permissions": [{"key": key, "label": label} for key, label in PERMISSIONS.items()],
        "categories": [
            {"key": "visit", "label": "ویزیت"},
            {"key": "drug", "label": "دارو"},
            {"key": "paraclinic", "label": "پاراکلینیک"},
            {"key": "service", "label": "خدمات"},
            {"key": "unknown", "label": "نامشخص"},
        ],
    }


@router.get("/health")
def health():
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION}
