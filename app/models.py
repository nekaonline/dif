"""مدل‌های پایگاه داده."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


def now() -> datetime:
    return datetime.now()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    full_name = Column(String(128), nullable=False, default="")
    password_hash = Column(String(256), nullable=False)
    role = Column(String(32), nullable=False, default="viewer")
    permissions = Column(Text, nullable=False, default="")
    is_active = Column(Boolean, nullable=False, default=True)
    must_change_password = Column(Boolean, nullable=False, default=False)
    phone = Column(String(32), default="")
    note = Column(String(256), default="")
    created_at = Column(DateTime, default=now)
    last_login_at = Column(DateTime, nullable=True)
    failed_attempts = Column(Integer, default=0)
    locked_until = Column(DateTime, nullable=True)

    @property
    def permission_list(self) -> list[str]:
        return [p for p in (self.permissions or "").split(",") if p]

    def set_permissions(self, values) -> None:
        self.permissions = ",".join(sorted(set(values)))


class Doctor(Base):
    __tablename__ = "doctors"

    id = Column(Integer, primary_key=True)
    full_name = Column(String(128), nullable=False)
    aliases = Column(String(256), default="")
    medical_code = Column(String(32), default="")
    national_code = Column(String(16), default="")
    specialty = Column(String(96), default="")
    department = Column(String(96), default="")
    phone = Column(String(32), default="")
    is_active = Column(Boolean, default=True)
    is_demo = Column(Boolean, default=False)
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=now)

    def alias_set(self) -> set[str]:
        names = {self.full_name}
        if self.aliases:
            names.update(a.strip() for a in self.aliases.split(",") if a.strip())
        return names


class Setting(Base):
    __tablename__ = "settings"

    key = Column(String(64), primary_key=True)
    value = Column(Text, nullable=False, default="")
    updated_at = Column(DateTime, default=now, onupdate=now)


class CatalogItem(Base):
    __tablename__ = "catalog_items"
    __table_args__ = (UniqueConstraint("normalized", name="uq_catalog_normalized"),)

    id = Column(Integer, primary_key=True)
    name = Column(String(256), nullable=False)
    normalized = Column(String(256), nullable=False, index=True)
    category = Column(String(24), nullable=False)
    source = Column(String(32), default="manual")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=now)


class Run(Base):
    __tablename__ = "runs"

    id = Column(Integer, primary_key=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=True, index=True)
    doctor_name = Column(String(128), default="")
    year = Column(Integer, nullable=False, index=True)
    month = Column(Integer, nullable=False, index=True)
    his_filename = Column(String(256), default="")
    insurance_filename = Column(String(256), default="")
    his_sheet = Column(String(96), default="")
    insurance_sheet = Column(String(96), default="")
    his_mapping = Column(Text, default="{}")
    insurance_mapping = Column(Text, default="{}")
    options = Column(Text, default="{}")
    stats = Column(Text, default="{}")
    warnings = Column(Text, default="[]")
    his_path = Column(String(512), default="")
    insurance_path = Column(String(512), default="")
    status = Column(String(24), default="done")
    is_demo = Column(Boolean, default=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=now, index=True)
    locked = Column(Boolean, default=False)

    doctor = relationship("Doctor", lazy="joined")
    records = relationship("RunRecord", back_populates="run", cascade="all, delete-orphan")
    discrepancies = relationship("Discrepancy", back_populates="run", cascade="all, delete-orphan")


class RunRecord(Base):
    __tablename__ = "run_records"

    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    source = Column(String(16), nullable=False)
    row_number = Column(Integer, default=0)
    patient_name = Column(String(128), default="")
    national_code = Column(String(16), default="")
    code_valid = Column(Boolean, default=False)
    patient_key = Column(String(64), default="")
    date = Column(String(16), default="")
    jalali_date = Column(String(16), default="")
    category = Column(String(24), default="")
    service_text = Column(String(256), default="")
    doctor_name = Column(String(128), default="")
    tariff_amount = Column(Float, default=0)
    patient_share = Column(Float, default=0)
    organization_share = Column(Float, default=0)
    tracking_code = Column(String(64), default="")
    raw = Column(Text, default="{}")

    run = relationship("Run", back_populates="records")


class Discrepancy(Base):
    __tablename__ = "discrepancies"

    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    type = Column(String(24), nullable=False, index=True)
    category = Column(String(24), default="", index=True)
    patient_name = Column(String(128), default="")
    national_code = Column(String(16), default="")
    date = Column(String(16), default="")
    jalali_date = Column(String(16), default="", index=True)
    weekday = Column(String(16), default="")
    doctor_id = Column(Integer, nullable=True, index=True)
    doctor_name = Column(String(128), default="")
    his_service = Column(String(256), default="")
    insurance_type = Column(String(256), default="")
    tariff_amount = Column(Float, default=0)
    patient_share = Column(Float, default=0)
    organization_share = Column(Float, default=0)
    tracking_code = Column(String(64), default="")
    insurance_tracking_code = Column(String(64), default="")
    detail = Column(String(256), default="")
    side = Column(String(16), default="")
    status = Column(String(24), default="open", index=True)
    note = Column(Text, default="")
    reviewed_by = Column(Integer, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=now)

    run = relationship("Run", back_populates="discrepancies")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=True)
    username = Column(String(64), default="")
    action = Column(String(64), default="")
    entity = Column(String(64), default="")
    entity_id = Column(String(64), default="")
    detail = Column(Text, default="")
    ip = Column(String(64), default="")
    created_at = Column(DateTime, default=now, index=True)


class Backup(Base):
    __tablename__ = "backups"

    id = Column(Integer, primary_key=True)
    filename = Column(String(256), nullable=False)
    path = Column(String(512), default="")
    size = Column(Integer, default=0)
    kind = Column(String(16), default="manual")
    note = Column(String(256), default="")
    created_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=now, index=True)
