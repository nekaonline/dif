"""هش رمز عبور، توکن نشست و سطوح دسترسی."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path

ITERATIONS = 210_000

PERMISSIONS: dict[str, str] = {
    "dashboard.view": "مشاهده داشبورد",
    "recon.run": "ثبت مغایرت‌گیری جدید (بارگذاری فایل)",
    "recon.view": "مشاهده گزارش‌های مغایرت",
    "recon.delete": "حذف پرونده‌های مغایرت",
    "discrepancy.update": "تغییر وضعیت بررسی مغایرت‌ها",
    "reports.view": "مشاهده گزارش‌های تحلیلی",
    "reports.export": "خروجی اکسل و چاپ گزارش‌ها",
    "doctors.manage": "مدیریت پزشکان",
    "catalog.manage": "مدیریت کاتالوگ خدمات",
    "users.manage": "مدیریت کاربران و دسترسی‌ها",
    "settings.manage": "تغییر تنظیمات برنامه",
    "backup.manage": "پشتیبان‌گیری و بازگردانی",
    "audit.view": "مشاهده گزارش عملیات",
}

ROLE_LABELS = {
    "admin": "مدیر سیستم",
    "accountant": "کارشناس حسابداری",
    "operator": "کارشناس مغایرت‌گیری",
    "viewer": "مشاهده‌گر",
}

DEFAULT_ROLE_PERMISSIONS: dict[str, list[str]] = {
    "admin": list(PERMISSIONS.keys()),
    "accountant": [
        "dashboard.view", "recon.run", "recon.view", "discrepancy.update",
        "reports.view", "reports.export", "doctors.manage", "catalog.manage",
        "backup.manage",
    ],
    "operator": [
        "dashboard.view", "recon.run", "recon.view", "discrepancy.update",
        "reports.view", "reports.export", "catalog.manage",
    ],
    "viewer": ["dashboard.view", "recon.view", "reports.view"],
}


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt, digest = stored.split("$")
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    computed = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iterations)
    ).hex()
    return hmac.compare_digest(computed, digest)


class SessionSigner:
    """امضای توکن نشست با کلید محلی (بدون وابستگی بیرونی)."""

    def __init__(self, secret: bytes):
        self.secret = secret

    @classmethod
    def from_file(cls, path: Path) -> "SessionSigner":
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            secret = path.read_bytes().strip()
        else:
            secret = secrets.token_bytes(48)
            path.write_bytes(secret)
        return cls(secret)

    def sign(self, payload: dict, hours: int = 12) -> str:
        body = dict(payload)
        body["exp"] = int(time.time() + hours * 3600)
        raw = base64.urlsafe_b64encode(json.dumps(body, separators=(",", ":")).encode("utf-8")).rstrip(b"=")
        signature = hmac.new(self.secret, raw, hashlib.sha256).digest()
        sig = base64.urlsafe_b64encode(signature).rstrip(b"=")
        return f"{raw.decode()}.{sig.decode()}"

    def verify(self, token: str) -> dict | None:
        try:
            raw_b64, sig_b64 = token.split(".")
            raw = raw_b64.encode()
            expected = hmac.new(self.secret, raw, hashlib.sha256).digest()
            actual = base64.urlsafe_b64decode(sig_b64 + "=" * (-len(sig_b64) % 4))
            if not hmac.compare_digest(expected, actual):
                return None
            payload = json.loads(base64.urlsafe_b64decode(raw_b64 + "=" * (-len(raw_b64) % 4)))
            if int(payload.get("exp", 0)) < time.time():
                return None
            return payload
        except Exception:  # noqa: BLE001
            return None


def effective_permissions(role: str, custom: list[str] | None) -> list[str]:
    if custom:
        return sorted(set(custom))
    return sorted(DEFAULT_ROLE_PERMISSIONS.get(role, []))


def has_permission(role: str, permissions: list[str], required: str) -> bool:
    if role == "admin":
        return True
    return required in permissions
