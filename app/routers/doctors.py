"""مدیریت پزشکان."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..classifier import ServiceClassifier
from ..columns import ParseError, detect_columns
from ..db import get_db
from ..deps import audit, get_current_user, require
from ..excel_reader import read_excel_rows
from ..models import Doctor, Run
from ..normalize import key_text, normalize_name, normalize_national_code
from ..recon_service import save_upload, validate_extension
from ..serializers import doctor_dict

router = APIRouter(prefix="/api/doctors", tags=["doctors"])


class DoctorPayload(BaseModel):
    full_name: str = Field(min_length=2, max_length=128)
    aliases: str = ""
    medical_code: str = ""
    national_code: str = ""
    specialty: str = ""
    department: str = ""
    phone: str = ""
    notes: str = ""
    is_active: bool = True


@router.get("")
def list_doctors(
    q: str = "",
    active_only: bool = False,
    page: int = 1,
    page_size: int = 100,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
):
    stmt = select(Doctor)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            Doctor.full_name.ilike(like)
            | Doctor.specialty.ilike(like)
            | Doctor.department.ilike(like)
            | Doctor.medical_code.ilike(like)
        )
    if active_only:
        stmt = stmt.where(Doctor.is_active.is_(True))
    stmt = stmt.order_by(Doctor.is_active.desc(), Doctor.full_name)

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    page = max(1, page)
    page_size = max(1, min(page_size, 300))
    doctors = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()

    run_counts = dict(
        db.execute(
            select(Run.doctor_id, func.count()).where(Run.doctor_id.in_([d.id for d in doctors] or [0])).group_by(Run.doctor_id)
        ).all()
    )
    return {
        "items": [doctor_dict(d, run_count=run_counts.get(d.id, 0)) for d in doctors],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("")
def create_doctor(payload: DoctorPayload, request: Request, db: Session = Depends(get_db),
                  user=Depends(require("doctors.manage"))):
    name = normalize_name(payload.full_name)
    if not name:
        raise HTTPException(status_code=400, detail="نام پزشک را وارد کنید.")
    exists = db.execute(select(Doctor).where(Doctor.full_name == name)).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=400, detail="پزشکی با همین نام قبلاً ثبت شده است.")
    doctor = Doctor(
        full_name=name,
        aliases=payload.aliases.strip(),
        medical_code=payload.medical_code.strip(),
        national_code=normalize_national_code(payload.national_code),
        specialty=payload.specialty.strip(),
        department=payload.department.strip(),
        phone=payload.phone.strip(),
        notes=payload.notes.strip(),
        is_active=payload.is_active,
    )
    db.add(doctor)
    db.commit()
    db.refresh(doctor)
    audit(db, user, "create_doctor", "doctor", doctor.id, f"افزودن پزشک {name}", request)
    db.commit()
    return {"doctor": doctor_dict(doctor, run_count=0), "message": "پزشک اضافه شد."}


@router.put("/{doctor_id}")
def update_doctor(doctor_id: int, payload: DoctorPayload, request: Request,
                  db: Session = Depends(get_db), user=Depends(require("doctors.manage"))):
    doctor = db.get(Doctor, doctor_id)
    if not doctor:
        raise HTTPException(status_code=404, detail="پزشک پیدا نشد.")
    name = normalize_name(payload.full_name)
    if not name:
        raise HTTPException(status_code=400, detail="نام پزشک را وارد کنید.")
    duplicate = db.execute(
        select(Doctor).where(Doctor.full_name == name, Doctor.id != doctor_id)
    ).scalar_one_or_none()
    if duplicate:
        raise HTTPException(status_code=400, detail="پزشک دیگری با همین نام وجود دارد.")

    doctor.full_name = name
    doctor.aliases = payload.aliases.strip()
    doctor.medical_code = payload.medical_code.strip()
    doctor.national_code = normalize_national_code(payload.national_code)
    doctor.specialty = payload.specialty.strip()
    doctor.department = payload.department.strip()
    doctor.phone = payload.phone.strip()
    doctor.notes = payload.notes.strip()
    doctor.is_active = payload.is_active
    db.commit()
    # نام پزشک در پرونده‌های قبلی هم به‌روزرسانی می‌شود
    db.query(Run).filter(Run.doctor_id == doctor.id).update({Run.doctor_name: doctor.full_name})
    db.commit()
    audit(db, user, "update_doctor", "doctor", doctor.id, f"ویرایش پزشک {name}", request)
    db.commit()
    run_count = db.execute(
        select(func.count()).select_from(Run).where(Run.doctor_id == doctor.id)
    ).scalar_one()
    return {"doctor": doctor_dict(doctor, run_count=run_count), "message": "تغییرات ذخیره شد."}


@router.delete("/{doctor_id}")
def delete_doctor(doctor_id: int, request: Request, db: Session = Depends(get_db),
                  user=Depends(require("doctors.manage"))):
    doctor = db.get(Doctor, doctor_id)
    if not doctor:
        raise HTTPException(status_code=404, detail="پزشک پیدا نشد.")
    run_count = db.execute(
        select(func.count()).select_from(Run).where(Run.doctor_id == doctor_id)
    ).scalar_one()
    if run_count:
        doctor.is_active = False
        db.commit()
        audit(db, user, "deactivate_doctor", "doctor", doctor_id,
              f"غیرفعال‌سازی پزشک {doctor.full_name} به دلیل وجود {run_count} پرونده", request)
        db.commit()
        return {
            "deactivated": True,
            "message": f"این پزشک {run_count} پرونده ثبت‌شده دارد؛ به‌جای حذف، غیرفعال شد.",
        }
    db.delete(doctor)
    db.commit()
    audit(db, user, "delete_doctor", "doctor", doctor_id, f"حذف پزشک {doctor.full_name}", request)
    db.commit()
    return {"deleted": True, "message": "پزشک حذف شد."}


@router.post("/import")
def import_doctors(file: UploadFile = File(...), db: Session = Depends(get_db),
                   user=Depends(require("doctors.manage"))):
    """افزودن گروهی پزشکان از فایل اکسل (ستون نام پزشک)."""
    validate_extension(file.filename or "")
    from ..config import TEMP_DIR
    import uuid

    target = TEMP_DIR / f"doctors_{uuid.uuid4().hex}{Path(file.filename or '').suffix}"
    try:
        save_upload(file, target)
        rows, _sheet = read_excel_rows(target)
    finally:
        target.unlink(missing_ok=True)

    names: list[str] = []
    try:
        detection = detect_columns("his", rows, [], ServiceClassifier())
        if "doctor_name" in detection.mapping:
            col = detection.mapping["doctor_name"].column
            start = (detection.header_row + 1) if detection.header_row is not None else 0
            names = [str(row[col]) for row in rows[start:] if col < len(row) and row[col]]
    except ParseError:
        names = []
    if not names:
        # ساده‌ترین حالت: ستونی که بیشترین مقدار شبیه نام پزشک دارد
        best_col, best_score = None, 0
        cols = max((len(r) for r in rows), default=0)
        for col in range(cols):
            values = [str(r[col]) for r in rows if col < len(r) and r[col]]
            if not values:
                continue
            score = sum(1 for v in values if "دکتر" in v or len(v.split()) >= 2)
            if score > best_score:
                best_col, best_score = col, score
        if best_col is None:
            raise HTTPException(status_code=400, detail="ستون نام پزشک در فایل پیدا نشد.")
        names = [str(row[best_col]) for row in rows if best_col < len(row) and row[best_col]]

    created, skipped = [], []
    existing = {key_text(d.full_name) for d in db.execute(select(Doctor)).scalars()}
    for raw in names:
        name = normalize_name(raw)
        if not name or len(name) < 3:
            continue
        key = key_text(name)
        if key in existing:
            skipped.append(name)
            continue
        existing.add(key)
        doctor = Doctor(full_name=name, is_active=True, notes="افزوده‌شده از فایل اکسل")
        db.add(doctor)
        created.append(name)
    db.commit()
    audit(db, user, "import_doctors", "doctor", "", f"افزودن {len(created)} پزشک از فایل", request)
    db.commit()
    return {"created": len(created), "skipped": len(skipped), "names": created[:50],
            "message": f"{len(created)} پزشک اضافه شد و {len(skipped)} پزشک تکراری نادیده گرفته شد."}
