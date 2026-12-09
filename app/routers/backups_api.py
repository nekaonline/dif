"""پشتیبان‌گیری دستی/خودکار، دانلود و بازگردانی."""
from __future__ import annotations

import shutil
import threading
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..backups import create_backup, prune_backups, restore_backup
from ..config import BACKUP_DIR, TEMP_DIR
from ..db import get_db, get_settings, update_settings
from ..deps import audit, get_current_user, require
from ..models import Backup, User
from ..recon_service import save_upload
from ..serializers import backup_dict

router = APIRouter(prefix="/api/backups", tags=["backups"])
RESTORE_LOCK = threading.Lock()


class BackupSettings(BaseModel):
    auto_enabled: bool | None = None
    interval_hours: int | None = None
    keep_count: int | None = None
    note: str | None = None


@router.get("")
def list_backups(db: Session = Depends(get_db), _user: User = Depends(require("backup.manage"))):
    items = db.execute(select(Backup).order_by(Backup.created_at.desc())).scalars().all()
    settings = get_settings(db)
    total_size = sum(item.size or 0 for item in items)
    return {
        "items": [backup_dict(item) for item in items],
        "total": len(items),
        "total_size": total_size,
        "settings": settings.get("backup", {}),
        "auto_enabled": settings.get("backup", {}).get("auto_enabled", True),
    }


@router.post("")
def make_backup(payload: BackupSettings | None = None, request: Request = None,
                db: Session = Depends(get_db), user: User = Depends(require("backup.manage"))):
    note = (payload.note if payload else "") or "پشتیبان دستی"
    record = create_backup(db, kind="manual", note=note, user_id=user.id)
    audit(db, user, "create_backup", "backup", record.id, f"پشتیبان دستی {record.filename}", request)
    db.commit()
    return {"backup": backup_dict(record), "message": "پشتیبان‌گیری با موفقیت انجام شد."}


@router.put("/settings")
def save_settings(payload: BackupSettings, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(require("backup.manage"))):
    current = get_settings(db).get("backup", {})
    patch = {}
    if payload.auto_enabled is not None:
        patch["auto_enabled"] = payload.auto_enabled
    if payload.interval_hours is not None:
        value = int(payload.interval_hours)
        if not 1 <= value <= 720:
            raise HTTPException(status_code=400, detail="فاصله پشتیبان‌گیری باید بین ۱ تا ۷۲۰ ساعت باشد.")
        patch["interval_hours"] = value
    if payload.keep_count is not None:
        value = int(payload.keep_count)
        if not 3 <= value <= 365:
            raise HTTPException(status_code=400, detail="تعداد نسخه‌های نگهداری باید بین ۳ تا ۳۶۵ باشد.")
        patch["keep_count"] = value
    merged = {**current, **patch}
    update_settings(db, {"backup": merged})
    prune_backups(db)
    audit(db, user, "backup_settings", "backup", "", str(patch), request)
    db.commit()
    return {"settings": merged, "message": "تنظیمات پشتیبان‌گیری ذخیره شد."}


@router.get("/{backup_id}/download")
def download_backup(backup_id: int, db: Session = Depends(get_db),
                    _user: User = Depends(require("backup.manage"))):
    record = db.get(Backup, backup_id)
    if not record or not record.path:
        raise HTTPException(status_code=404, detail="فایل پشتیبان پیدا نشد.")
    path = Path(record.path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="فایل پشتیبان روی دیسک موجود نیست.")
    return FileResponse(path, filename=record.filename, media_type="application/zip")


@router.delete("/{backup_id}")
def delete_backup(backup_id: int, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(require("backup.manage"))):
    record = db.get(Backup, backup_id)
    if not record:
        raise HTTPException(status_code=404, detail="پشتیبان پیدا نشد.")
    filename = record.filename
    if record.path:
        Path(record.path).unlink(missing_ok=True)
    db.delete(record)
    db.commit()
    audit(db, user, "delete_backup", "backup", backup_id, f"حذف پشتیبان {filename}", request)
    db.commit()
    return {"message": "فایل پشتیبان حذف شد."}


@router.post("/{backup_id}/restore")
def restore(backup_id: int, request: Request, db: Session = Depends(get_db),
            user: User = Depends(require("backup.manage"))):
    record = db.get(Backup, backup_id)
    if not record or not record.path:
        raise HTTPException(status_code=404, detail="فایل پشتیبان پیدا نشد.")
    path = Path(record.path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="فایل پشتیبان روی دیسک موجود نیست.")
    return _do_restore(path, db, user, request)


@router.post("/restore-upload")
def restore_upload(file: UploadFile = File(...), request: Request = None,
                   db: Session = Depends(get_db), user: User = Depends(require("backup.manage"))):
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="فقط فایل پشتیبان با پسوند zip قابل بازگردانی است.")
    target = TEMP_DIR / f"restore_{uuid.uuid4().hex}.zip"
    try:
        save_upload(file, target)
        return _do_restore(target, db, user, request)
    finally:
        target.unlink(missing_ok=True)


def _do_restore(path: Path, db: Session, user: User, request: Request | None):
    if not RESTORE_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="یک عملیات بازگردانی دیگر در حال اجراست؛ کمی بعد تلاش کنید.")
    try:
        db.commit()
        result = restore_backup(db, path, user_id=user.id)
        db.expire_all()
        audit(db, user, "restore_backup", "backup", path.name,
              f"بازگردانی از {path.name} | {result.get('counts')}", request)
        db.commit()
        return {
            "message": "بازگردانی با موفقیت انجام شد. لطفاً صفحه را بازخوانی کنید.",
            "counts": result.get("counts", {}),
            "meta": result.get("meta", {}),
            "safety_backup": result.get("safety_backup"),
        }
    finally:
        RESTORE_LOCK.release()
