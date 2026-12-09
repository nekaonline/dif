"""مسیرها و تنظیمات پایه‌ی برنامه."""
from __future__ import annotations

import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
# در حالت exe، فایل‌های استاتیک داخل بسته و داده‌ها کنار فایل اجرایی قرار می‌گیرند.
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
BASE_DIR = BUNDLE_DIR if FROZEN else Path(__file__).resolve().parent.parent
_DEFAULT_DATA_DIR = (Path(sys.executable).resolve().parent / "data") if FROZEN else BASE_DIR / "data"
DATA_DIR = Path(os.environ.get("DIF_DATA_DIR", _DEFAULT_DATA_DIR)).resolve()
DB_PATH = DATA_DIR / "dif.db"
UPLOAD_DIR = DATA_DIR / "uploads"
BACKUP_DIR = DATA_DIR / "backups"
TEMP_DIR = DATA_DIR / "tmp"
SECRET_PATH = DATA_DIR / "secret.key"
LOG_DIR = DATA_DIR / "logs"

APP_NAME = "سامانه مغایرت‌گیری ویزیت پزشکان"
APP_VERSION = "1.0.0"


def ensure_dirs() -> None:
    for path in (DATA_DIR, UPLOAD_DIR, BACKUP_DIR, TEMP_DIR, LOG_DIR):
        path.mkdir(parents=True, exist_ok=True)
