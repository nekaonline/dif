"""پشتیبان‌گیری و بازگردانی پایگاه داده و فایل‌های بارگذاری‌شده."""
from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import APP_VERSION, BACKUP_DIR, DB_PATH, UPLOAD_DIR
from .db import SessionLocal, engine, get_settings
from .models import Backup

RESTORABLE_TABLES = [
    "users",
    "doctors",
    "settings",
    "catalog_items",
    "runs",
    "run_records",
    "discrepancies",
]


def _snapshot_database(destination: Path) -> None:
    """کپی امن پایگاه داده با استفاده از API پشتیبان SQLite (سازگار با WAL)."""
    source = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    target = sqlite3.connect(str(destination))
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


def create_backup(db: Session, *, kind: str = "manual", note: str = "",
                  user_id: int | None = None) -> Backup:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"dif_backup_{stamp}_{kind}.zip"
    path = BACKUP_DIR / filename
    meta = {
        "app": "dif-visit-reconciliation",
        "version": APP_VERSION,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "kind": kind,
        "note": note,
    }
    with tempfile.TemporaryDirectory() as tmp:
        tmp_db = Path(tmp) / "dif.db"
        _snapshot_database(tmp_db)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(tmp_db, "dif.db")
            archive.writestr("meta.json", json.dumps(meta, ensure_ascii=False, indent=2))
            if UPLOAD_DIR.exists():
                for file in UPLOAD_DIR.rglob("*"):
                    if file.is_file():
                        archive.write(file, Path("uploads") / file.relative_to(UPLOAD_DIR))

    record = Backup(
        filename=filename,
        path=str(path),
        size=path.stat().st_size,
        kind=kind,
        note=note,
        created_by=user_id,
        created_at=datetime.now(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    prune_backups(db)
    return record


def prune_backups(db: Session) -> int:
    settings = get_settings(db)
    keep = int(settings.get("backup", {}).get("keep_count", 20) or 20)
    keep = max(3, keep)
    records = list(
        db.execute(select(Backup).order_by(Backup.created_at.desc())).scalars()
    )
    removed = 0
    for record in records[keep:]:
        Path(record.path).unlink(missing_ok=True) if record.path else None
        db.delete(record)
        removed += 1
    if removed:
        db.commit()
    return removed


def _extract_backup(zip_path: Path, workdir: Path) -> tuple[Path, dict]:
    if not zipfile.is_zipfile(zip_path):
        raise ValueError("فایل انتخاب‌شده یک فایل پشتیبان معتبر (zip) نیست.")
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        if "dif.db" not in names:
            raise ValueError("فایل پشتیبان، پایگاه داده (dif.db) را ندارد.")
        for member in names:
            # جلوگیری از خروج از مسیر (Zip Slip)
            target = (workdir / member).resolve()
            if not str(target).startswith(str(workdir.resolve())):
                raise ValueError("ساختار فایل پشتیبان نامعتبر است.")
        archive.extractall(workdir)
        meta = {}
        if "meta.json" in names:
            try:
                meta = json.loads(archive.read("meta.json").decode("utf-8"))
            except json.JSONDecodeError:
                meta = {}
    return workdir / "dif.db", meta


def restore_backup(db: Session, zip_path: Path, *, user_id: int | None = None) -> dict:
    """بازگردانی داده‌ها از فایل پشتیبان.

    ابتدا از وضعیت فعلی یک پشتیبان خودکار گرفته می‌شود، سپس داده‌های جداول
    اصلی جایگزین می‌شوند (فایل دیتابیس تعویض نمی‌شود تا اتصال‌های باز نشکند).
    """
    # پشتیبان پیش از بازگردانی
    safety = create_backup(db, kind="pre-restore", note="پشتیبان خودکار پیش از بازگردانی", user_id=user_id)

    with tempfile.TemporaryDirectory() as tmp:
        backup_db, meta = _extract_backup(zip_path, Path(tmp))
        _restore_tables(backup_db)
        restored_uploads = Path(tmp) / "uploads"
        if restored_uploads.exists():
            UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
            for item in UPLOAD_DIR.iterdir():
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    item.unlink(missing_ok=True)
            shutil.copytree(restored_uploads, UPLOAD_DIR, dirs_exist_ok=True)
        counts = _table_counts(backup_db)

    engine.dispose()
    return {
        "meta": meta,
        "counts": counts,
        "safety_backup": safety.filename,
    }


def _restore_tables(backup_db: Path) -> None:
    connection = sqlite3.connect(str(DB_PATH))
    try:
        connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute("ATTACH DATABASE ? AS restored", (str(backup_db),))
        current_tables = {
            row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        restored_tables = {
            row[0]
            for row in connection.execute("SELECT name FROM restored.sqlite_master WHERE type='table'")
        }
        with connection:
            for table in RESTORABLE_TABLES:
                if table not in current_tables or table not in restored_tables:
                    continue
                current_cols = [row[1] for row in connection.execute(f"PRAGMA main.table_info({table})")]
                restored_cols = [row[1] for row in connection.execute(f"PRAGMA restored.table_info({table})")]
                common = [col for col in current_cols if col in restored_cols]
                if not common:
                    continue
                cols = ", ".join(f'"{col}"' for col in common)
                connection.execute(f"DELETE FROM main.{table}")
                connection.execute(
                    f"INSERT INTO main.{table} ({cols}) SELECT {cols} FROM restored.{table}"
                )
        connection.commit()
        # پایگاه‌داده پیوست با بستن اتصال به‌صورت خودکار جدا می‌شود؛ DETACH در حالت WAL خطا می‌دهد.
    finally:
        connection.close()


def _table_counts(backup_db: Path) -> dict:
    connection = sqlite3.connect(str(backup_db))
    try:
        counts = {}
        for table in RESTORABLE_TABLES:
            try:
                counts[table] = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except sqlite3.Error:
                continue
        return counts
    finally:
        connection.close()


def auto_backup_due(db: Session) -> bool:
    settings = get_settings(db)
    backup = settings.get("backup", {})
    if not backup.get("auto_enabled", True):
        return False
    interval = max(1, int(backup.get("interval_hours", 24) or 24))
    last_run = backup.get("last_run")
    if not last_run:
        return True
    try:
        last = datetime.fromisoformat(last_run)
    except ValueError:
        return True
    return (datetime.now() - last).total_seconds() >= interval * 3600


def run_auto_backup() -> Backup | None:
    db = SessionLocal()
    try:
        if not auto_backup_due(db):
            return None
        record = create_backup(db, kind="auto", note="پشتیبان خودکار زمان‌بندی‌شده")
        settings = get_settings(db)
        backup_settings = dict(settings.get("backup", {}))
        backup_settings["last_run"] = datetime.now().isoformat(timespec="seconds")
        from .db import update_settings

        update_settings(db, {"backup": backup_settings})
        return record
    finally:
        db.close()
