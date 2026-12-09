"""داشبورد مدیریتی."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..analytics import dashboard_data
from ..db import get_db, get_settings
from ..deps import get_current_user
from ..jalali import today_jalali
from ..models import User

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("")
def dashboard(year: int | None = None, db: Session = Depends(get_db),
              _user: User = Depends(get_current_user)):
    data = dashboard_data(db, year)
    settings = get_settings(db)
    data["hospital_name"] = settings.get("general", {}).get("hospital_name", "")
    data["today"] = today_jalali()
    return data
