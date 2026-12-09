"""گزارش عملیات کاربران."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require
from ..models import AuditLog, User

router = APIRouter(prefix="/api/audit", tags=["audit"])

ACTION_LABELS = {
    "login": "ورود به سامانه",
    "logout": "خروج از سامانه",
    "login_failed": "تلاش ناموفق ورود",
    "change_password": "تغییر رمز",
    "update_profile": "ویرایش پروفایل",
    "create_user": "ایجاد کاربر",
    "update_user": "ویرایش کاربر",
    "deactivate_user": "غیرفعال‌سازی کاربر",
    "reset_password": "بازنشانی رمز",
    "create_doctor": "افزودن پزشک",
    "update_doctor": "ویرایش پزشک",
    "delete_doctor": "حذف پزشک",
    "import_doctors": "افزودن گروهی پزشکان",
    "run_reconciliation": "اجرای مغایرت‌گیری",
    "delete_run": "حذف پرونده",
    "export_run": "خروجی اکسل مغایرت",
    "export_report": "خروجی اکسل گزارش",
    "update_discrepancy": "تغییر وضعیت مغایرت",
    "bulk_discrepancy_status": "تغییر گروهی وضعیت",
    "create_backup": "پشتیبان‌گیری",
    "restore_backup": "بازگردانی پشتیبان",
    "delete_backup": "حذف پشتیبان",
    "update_settings": "تغییر تنظیمات",
    "create_catalog": "افزودن خدمت",
    "update_catalog": "ویرایش خدمت",
    "delete_catalog": "حذف خدمت",
    "bulk_catalog": "افزودن گروهی خدمات",
}


@router.get("")
def list_audit(
    q: str = "",
    action: str = "",
    page: int = 1,
    page_size: int = 40,
    db: Session = Depends(get_db),
    _user: User = Depends(require("audit.view")),
):
    stmt = select(AuditLog)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            AuditLog.username.ilike(like) | AuditLog.detail.ilike(like) | AuditLog.action.ilike(like)
        )
    if action:
        stmt = stmt.where(AuditLog.action == action)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    page = max(1, page)
    page_size = max(1, min(page_size, 200))
    items = db.execute(
        stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return {
        "items": [
            {
                "id": item.id,
                "username": item.username,
                "action": item.action,
                "action_label": ACTION_LABELS.get(item.action, item.action),
                "detail": item.detail,
                "ip": item.ip,
                "created_at": item.created_at.strftime("%Y-%m-%d %H:%M:%S") if item.created_at else "",
            }
            for item in items
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, (total + page_size - 1) // page_size),
    }
