"""وابستگی‌های مشترک API: نشست کاربر، کنترل دسترسی و ثبت رویداد."""
from __future__ import annotations

from datetime import datetime

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from .config import SECRET_PATH
from .db import get_db
from .models import AuditLog, User
from .security import DEFAULT_ROLE_PERMISSIONS, SessionSigner

COOKIE_NAME = "dif_session"
signer = SessionSigner.from_file(SECRET_PATH)


def user_permissions(user: User) -> list[str]:
    perms = user.permission_list
    if perms:
        return perms
    return DEFAULT_ROLE_PERMISSIONS.get(user.role, [])


def current_user_optional(request: Request, db: Session = Depends(get_db)) -> User | None:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    payload = signer.verify(token)
    if not payload:
        return None
    user = db.get(User, payload.get("uid"))
    if not user or not user.is_active:
        return None
    return user


def get_current_user(user: User | None = Depends(current_user_optional)) -> User:
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="برای ادامه وارد شوید.")
    return user


def require(permission: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role == "admin" or permission in user_permissions(user):
            return user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="شما به این بخش دسترسی ندارید. با مدیر سیستم تماس بگیرید.",
        )

    return dependency


def audit(db: Session, user: User | None, action: str, entity: str = "", entity_id="",
          detail: str = "", request: Request | None = None) -> None:
    ip = ""
    if request:
        ip = request.headers.get("x-forwarded-for", "") or (request.client.host if request.client else "")
    db.add(
        AuditLog(
            user_id=user.id if user else None,
            username=user.username if user else "system",
            action=action,
            entity=entity,
            entity_id=str(entity_id or ""),
            detail=detail[:2000],
            ip=ip[:60],
            created_at=datetime.now(),
        )
    )
