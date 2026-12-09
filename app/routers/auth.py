"""ورود، خروج و مدیریت نشست کاربر."""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db, get_settings
from ..deps import COOKIE_NAME, audit, get_current_user, signer
from ..models import User
from ..security import hash_password, verify_password
from ..serializers import bootstrap_payload, user_dict

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginPayload(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)
    remember: bool = False


class ChangePasswordPayload(BaseModel):
    current_password: str
    new_password: str = Field(min_length=4, max_length=128)


class ProfilePayload(BaseModel):
    full_name: str = Field(default="", max_length=128)
    phone: str = Field(default="", max_length=32)


def _set_session_cookie(response: Response, user: User, hours: int) -> None:
    token = signer.sign({"uid": user.id, "u": user.username}, hours=hours)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=hours * 3600,
        httponly=True,
        samesite="lax",
        path="/",
    )


@router.post("/login")
def login(payload: LoginPayload, request: Request, response: Response, db: Session = Depends(get_db)):
    settings = get_settings(db)
    security = settings.get("security", {})
    max_attempts = int(security.get("max_login_attempts", 5) or 5)
    lock_minutes = int(security.get("lock_minutes", 10) or 10)

    username = payload.username.strip()
    user = db.execute(
        select(User).where(func.lower(User.username) == username.lower())
    ).scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=401, detail="نام کاربری یا رمز عبور اشتباه است.")

    if user.locked_until and user.locked_until > datetime.now():
        remaining = int((user.locked_until - datetime.now()).total_seconds() // 60) + 1
        raise HTTPException(
            status_code=423,
            detail=f"حساب کاربری به دلیل تلاش‌های ناموفق موقتاً قفل است. {remaining} دقیقه دیگر تلاش کنید.",
        )

    if not user.is_active:
        raise HTTPException(status_code=403, detail="این حساب کاربری غیرفعال شده است.")

    if not verify_password(payload.password, user.password_hash):
        user.failed_attempts = (user.failed_attempts or 0) + 1
        if user.failed_attempts >= max_attempts:
            user.locked_until = datetime.now() + timedelta(minutes=lock_minutes)
            user.failed_attempts = 0
        db.commit()
        audit(db, user, "login_failed", "user", user.id, "تلاش ناموفق برای ورود", request)
        db.commit()
        raise HTTPException(status_code=401, detail="نام کاربری یا رمز عبور اشتباه است.")

    user.failed_attempts = 0
    user.locked_until = None
    user.last_login_at = datetime.now()
    db.commit()

    hours = int(security.get("session_hours", 12) or 12)
    if payload.remember:
        hours = max(hours, 24 * 7)
    _set_session_cookie(response, user, hours)
    audit(db, user, "login", "user", user.id, "ورود موفق به سامانه", request)
    db.commit()

    return bootstrap_payload(user, settings)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    from ..deps import current_user_optional

    user = current_user_optional(request, db)
    if user:
        audit(db, user, "logout", "user", user.id, "خروج از سامانه", request)
        db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return bootstrap_payload(user, get_settings(db))


@router.post("/change-password")
def change_password(payload: ChangePasswordPayload, request: Request,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settings = get_settings(db)
    min_length = int(settings.get("security", {}).get("password_min_length", 6) or 6)
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="رمز عبور فعلی صحیح نیست.")
    if len(payload.new_password) < min_length:
        raise HTTPException(status_code=400, detail=f"رمز جدید باید حداقل {min_length} کاراکتر باشد.")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="رمز جدید باید با رمز فعلی تفاوت داشته باشد.")
    user_obj = db.get(User, user.id)
    user_obj.password_hash = hash_password(payload.new_password)
    user_obj.must_change_password = False
    db.commit()
    audit(db, user_obj, "change_password", "user", user_obj.id, "تغییر رمز عبور توسط کاربر", request)
    db.commit()
    return {"ok": True, "message": "رمز عبور با موفقیت تغییر کرد."}


@router.put("/profile")
def update_profile(payload: ProfilePayload, request: Request,
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user_obj = db.get(User, user.id)
    user_obj.full_name = payload.full_name.strip() or user_obj.full_name
    user_obj.phone = payload.phone.strip()
    db.commit()
    audit(db, user_obj, "update_profile", "user", user_obj.id, "به‌روزرسانی مشخصات کاربری", request)
    db.commit()
    return {"user": user_dict(user_obj)}


@router.get("/permissions")
def my_permissions(user: User = Depends(get_current_user)):
    from ..deps import user_permissions

    return {"permissions": user_permissions(user), "role": user.role}
