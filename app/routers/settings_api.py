"""تنظیمات کلی برنامه."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..db import get_db, get_settings, update_settings
from ..deps import audit, get_current_user, require
from ..models import User
from ..recon_service import MONTH_NAMES
from ..themes import THEMES, THEME_IDS

router = APIRouter(prefix="/api/settings", tags=["settings"])

MATCH_MODES = [
    {"value": "lenient", "label": "هوشمند (پیشنهادی)", "hint": "نوع نامشخص با هر دسته‌ای در همان روز تطبیق داده می‌شود"},
    {"value": "strict", "label": "سختگیرانه", "hint": "نوع خدمت باید دقیقاً یکسان باشد"},
    {"value": "ignore_category", "label": "بر اساس بیمار و روز", "hint": "نوع خدمت در تطبیق نادیده گرفته می‌شود"},
]


def _validate(patch: dict) -> dict:
    general = patch.get("general", {})
    if "theme" in general and general["theme"] not in THEME_IDS:
        raise HTTPException(status_code=400, detail="تم انتخابی معتبر نیست.")
    if "hospital_name" in general and len(str(general["hospital_name"])) > 160:
        raise HTTPException(status_code=400, detail="نام بیمارستان بیش از حد طولانی است.")

    comparison = patch.get("comparison", {})
    if "category_match_mode" in comparison and comparison["category_match_mode"] not in (
        "strict", "lenient", "ignore_category"
    ):
        raise HTTPException(status_code=400, detail="شیوه تطبیق نامعتبر است.")
    if "match_mode" in comparison and comparison["match_mode"] not in ("code", "name", "auto"):
        raise HTTPException(status_code=400, detail="شیوه تطبیق بیمار نامعتبر است.")
    if "date_order" in comparison and comparison["date_order"] not in ("auto", "day_month", "month_day"):
        raise HTTPException(status_code=400, detail="ترتیب تاریخ نامعتبر است.")
    if "max_per_category_per_day" in comparison:
        value = int(comparison["max_per_category_per_day"] or 1)
        if value < 1 or value > 10:
            raise HTTPException(status_code=400, detail="حداکثر تعداد در روز باید بین ۱ و ۱۰ باشد.")
        comparison["max_per_category_per_day"] = value

    backup = patch.get("backup", {})
    if "interval_hours" in backup:
        value = int(backup["interval_hours"] or 24)
        if value < 1 or value > 720:
            raise HTTPException(status_code=400, detail="فاصله پشتیبان‌گیری باید بین ۱ تا ۷۲۰ ساعت باشد.")
        backup["interval_hours"] = value
    if "keep_count" in backup:
        value = int(backup["keep_count"] or 20)
        if value < 3 or value > 365:
            raise HTTPException(status_code=400, detail="تعداد نسخه‌های نگهداری‌شده باید بین ۳ تا ۳۶۵ باشد.")
        backup["keep_count"] = value

    security = patch.get("security", {})
    if "session_hours" in security:
        value = int(security["session_hours"] or 12)
        if value < 1 or value > 720:
            raise HTTPException(status_code=400, detail="مدت اعتبار نشست باید بین ۱ تا ۷۲۰ ساعت باشد.")
        security["session_hours"] = value
    if "password_min_length" in security:
        value = int(security["password_min_length"] or 6)
        if value < 4 or value > 32:
            raise HTTPException(status_code=400, detail="حداقل طول رمز باید بین ۴ تا ۳۲ باشد.")
        security["password_min_length"] = value
    return patch


def settings_payload(settings: dict) -> dict:
    return {
        "settings": settings,
        "themes": THEMES,
        "months": [{"value": i + 1, "label": name} for i, name in enumerate(MONTH_NAMES)],
        "match_modes": MATCH_MODES,
    }


@router.get("")
def read_settings(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    return settings_payload(get_settings(db))


@router.put("")
def write_settings(patch: dict, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(require("settings.manage"))):
    if not isinstance(patch, dict):
        raise HTTPException(status_code=400, detail="ساختار تنظیمات نامعتبر است.")
    allowed = {"general", "comparison", "backup", "security", "reports", "catalog"}
    filtered = {k: v for k, v in patch.items() if k in allowed}
    if not filtered:
        raise HTTPException(status_code=400, detail="هیچ تنظیم معتبری ارسال نشد.")
    filtered = _validate(filtered)
    merged = update_settings(db, filtered)
    audit(db, user, "update_settings", "settings", "", "تغییر تنظیمات: " + ", ".join(filtered), request)
    db.commit()
    return {"settings": merged, "message": "تنظیمات ذخیره شد."}


@router.delete("/demo-data")
def delete_demo_data(request: Request, db: Session = Depends(get_db),
                     user: User = Depends(require("settings.manage"))):
    """حذف پرونده‌های نمونه‌ای که در اولین اجرا ساخته شده‌اند."""
    from ..demo import remove_demo_data

    count = remove_demo_data()
    audit(db, user, "delete_demo_data", "run", "", f"حذف {count} پرونده نمونه", request)
    db.commit()
    return {"deleted": count, "message": f"{count} پرونده نمونه حذف شد."}
