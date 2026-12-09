"""مدیریت کاربران و سطوح دسترسی."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, get_current_user, require
from ..models import User
from ..security import DEFAULT_ROLE_PERMISSIONS, PERMISSIONS, ROLE_LABELS, hash_password
from ..serializers import user_dict

router = APIRouter(prefix="/api/users", tags=["users"])


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    full_name: str = Field(default="", max_length=128)
    password: str = Field(min_length=4, max_length=128)
    role: str = "viewer"
    permissions: list[str] | None = None
    phone: str = ""
    note: str = ""


class UserUpdate(BaseModel):
    full_name: str | None = None
    role: str | None = None
    permissions: list[str] | None = None
    is_active: bool | None = None
    phone: str | None = None
    note: str | None = None


class PasswordReset(BaseModel):
    new_password: str = Field(min_length=4, max_length=128)
    must_change: bool = True


def _validate_role(role: str) -> str:
    if role not in ROLE_LABELS:
        raise HTTPException(status_code=400, detail="نقش انتخاب‌شده معتبر نیست.")
    return role


def _validate_permissions(values: list[str] | None) -> list[str]:
    if values is None:
        return []
    invalid = [v for v in values if v not in PERMISSIONS]
    if invalid:
        raise HTTPException(status_code=400, detail=f"دسترسی نامعتبر: {invalid[0]}")
    return values


def _active_admins(db: Session, exclude_id: int | None = None) -> int:
    stmt = select(func.count()).select_from(User).where(User.role == "admin", User.is_active.is_(True))
    if exclude_id:
        stmt = stmt.where(User.id != exclude_id)
    return db.execute(stmt).scalar_one()


@router.get("")
def list_users(q: str = "", db: Session = Depends(get_db), _user: User = Depends(require("users.manage"))):
    stmt = select(User).order_by(User.created_at)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(User.username.ilike(like) | User.full_name.ilike(like))
    users = db.execute(stmt).scalars().all()
    return {
        "items": [user_dict(u) for u in users],
        "permissions_catalog": [{"key": k, "label": v} for k, v in PERMISSIONS.items()],
        "roles": [{"key": k, "label": v, "permissions": DEFAULT_ROLE_PERMISSIONS[k]} for k, v in ROLE_LABELS.items()],
    }


@router.post("")
def create_user(payload: UserCreate, request: Request, db: Session = Depends(get_db),
                admin: User = Depends(require("users.manage"))):
    username = payload.username.strip()
    exists = db.execute(select(User).where(func.lower(User.username) == username.lower())).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=400, detail="این نام کاربری قبلاً ثبت شده است.")
    role = _validate_role(payload.role)
    perms = _validate_permissions(payload.permissions)
    user = User(
        username=username,
        full_name=payload.full_name.strip() or username,
        password_hash=hash_password(payload.password),
        role=role,
        is_active=True,
        must_change_password=True,
        phone=payload.phone.strip(),
        note=payload.note.strip(),
    )
    user.set_permissions(perms if perms else DEFAULT_ROLE_PERMISSIONS[role])
    db.add(user)
    db.commit()
    db.refresh(user)
    audit(db, admin, "create_user", "user", user.id, f"ایجاد کاربر {username}", request)
    db.commit()
    return {"user": user_dict(user), "message": "کاربر با موفقیت ایجاد شد."}


@router.put("/{user_id}")
def update_user(user_id: int, payload: UserUpdate, request: Request, db: Session = Depends(get_db),
                admin: User = Depends(require("users.manage"))):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="کاربر پیدا نشد.")
    if payload.role is not None:
        user.role = _validate_role(payload.role)
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip() or user.full_name
    if payload.phone is not None:
        user.phone = payload.phone.strip()
    if payload.note is not None:
        user.note = payload.note.strip()
    if payload.permissions is not None:
        user.set_permissions(_validate_permissions(payload.permissions))
    if payload.is_active is not None:
        if not payload.is_active:
            if user.id == admin.id:
                raise HTTPException(status_code=400, detail="نمی‌توانید حساب خودتان را غیرفعال کنید.")
            if user.role == "admin" and _active_admins(db, exclude_id=user.id) == 0:
                raise HTTPException(status_code=400, detail="حداقل یک مدیر فعال باید در سیستم باقی بماند.")
        user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    audit(db, admin, "update_user", "user", user.id, f"به‌روزرسانی کاربر {user.username}", request)
    db.commit()
    return {"user": user_dict(user), "message": "تغییرات ذخیره شد."}


@router.post("/{user_id}/reset-password")
def reset_password(user_id: int, payload: PasswordReset, request: Request,
                   db: Session = Depends(get_db), admin: User = Depends(require("users.manage"))):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="کاربر پیدا نشد.")
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = payload.must_change
    user.failed_attempts = 0
    user.locked_until = None
    db.commit()
    audit(db, admin, "reset_password", "user", user.id, f"بازنشانی رمز کاربر {user.username}", request)
    db.commit()
    return {"message": "رمز عبور بازنشانی شد."}


@router.delete("/{user_id}")
def deactivate_user(user_id: int, request: Request, db: Session = Depends(get_db),
                    admin: User = Depends(require("users.manage"))):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="کاربر پیدا نشد.")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="حساب خودتان را نمی‌توانید حذف کنید.")
    if user.role == "admin" and _active_admins(db, exclude_id=user.id) == 0:
        raise HTTPException(status_code=400, detail="حداقل یک مدیر فعال باید باقی بماند.")
    user.is_active = False
    db.commit()
    audit(db, admin, "deactivate_user", "user", user.id, f"غیرفعال‌سازی کاربر {user.username}", request)
    db.commit()
    return {"message": "کاربر غیرفعال شد. سابقه او در سیستم باقی می‌ماند."}


@router.get("/me/summary")
def my_summary(user: User = Depends(get_current_user)):
    return user_dict(user)
