"""گزارش‌های تحلیلی با خروجی اکسل."""
from __future__ import annotations

from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ..analytics import REPORT_INDEX, build_report, reports_catalog
from ..config import APP_VERSION
from ..db import get_db, get_settings
from ..deps import audit, get_current_user, require
from ..jalali import today_jalali
from ..models import Doctor, User
from ..recon_service import MONTH_NAMES
from ..themes import get_theme
from ..xlsx_writer import write_report_workbook

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("")
def list_reports(_user: User = Depends(require("reports.view"))):
    year = today_jalali()[0]
    return {
        "items": reports_catalog(),
        "current_year": year,
        "months": [{"value": i + 1, "label": name} for i, name in enumerate(MONTH_NAMES)],
    }


def _period_label(year: int, month: int | None, doctor_name: str | None) -> str:
    parts = [f"{MONTH_NAMES[month - 1]} {year}" if month else f"سال {year}"]
    if doctor_name:
        parts.append(f"پزشک: {doctor_name}")
    return " | ".join(parts)


@router.get("/{key}")
def get_report(
    key: str,
    year: int | None = None,
    month: int | None = None,
    doctor_id: int | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require("reports.view")),
):
    if key not in REPORT_INDEX:
        raise HTTPException(status_code=404, detail="گزارش مورد نظر پیدا نشد.")
    year = year or today_jalali()[0]
    doctor_name = None
    if doctor_id:
        doctor = db.get(Doctor, doctor_id)
        if not doctor:
            raise HTTPException(status_code=404, detail="پزشک پیدا نشد.")
        doctor_name = doctor.full_name
    report = build_report(db, key, year, month, doctor_id, doctor_name)
    report["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    report["hospital_name"] = get_settings(db).get("general", {}).get("hospital_name", "")
    return report


@router.get("/{key}/export")
def export_report(
    key: str,
    year: int | None = None,
    month: int | None = None,
    doctor_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require("reports.export")),
):
    if key not in REPORT_INDEX:
        raise HTTPException(status_code=404, detail="گزارش مورد نظر پیدا نشد.")
    year = year or today_jalali()[0]
    doctor_name = None
    if doctor_id:
        doctor = db.get(Doctor, doctor_id)
        doctor_name = doctor.full_name if doctor else None
    report = build_report(db, key, year, month, doctor_id, doctor_name)
    settings = get_settings(db)
    general = settings.get("general", {})
    content = write_report_workbook(
        report,
        hospital_name=general.get("hospital_name", ""),
        period_label=_period_label(year, month, doctor_name),
        theme_id=general.get("theme", "teal"),
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
    )
    filename = f"report_{key}_{year}_{month or 'all'}.xlsx"
    display = f"گزارش_{report['title']}_{year}.xlsx".replace("/", "-")
    audit(db, user, "export_report", "report", key, f"خروجی اکسل گزارش {report['title']}", None)
    db.commit()
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(display)}"
        },
    )
