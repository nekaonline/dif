"""تفکیک خودکار ردیف‌های یک فایل چندپزشکی و تخصیص ردیف‌های بیمه به پزشک مربوط."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .models import Doctor
from .normalize import name_key
from .parsers import ParsedFile, ParsedRecord

UNKNOWN_DOCTOR = "نامشخص"
UNASSIGNED_DOCTOR = "بیمه بدون پزشک"


@dataclass
class DoctorBucket:
    """ردیف‌های HIS یک پزشک (یا نام ناشناخته) در فایل."""

    raw_name: str
    key: str
    doctor: Doctor | None = None
    records: list[ParsedRecord] = field(default_factory=list)
    insurance: list[ParsedRecord] = field(default_factory=list)

    @property
    def is_new(self) -> bool:
        return self.doctor is None and self.can_create

    @property
    def can_create(self) -> bool:
        """نام‌های واقعی قابل ساخت‌اند؛ «نامشخص» پزشک جدید نمی‌سازد."""
        return bool(self.raw_name) and self.raw_name != UNKNOWN_DOCTOR

    @property
    def display_name(self) -> str:
        if self.doctor:
            return self.doctor.full_name
        if not self.can_create:
            return "پزشک نامشخص"
        return self.raw_name

    def to_dict(self) -> dict:
        return {
            "raw_name": self.raw_name,
            "doctor_id": self.doctor.id if self.doctor else None,
            "name": self.display_name,
            "is_new": self.is_new,
            "his_rows": len(self.records),
            "insurance_rows": len(self.insurance),
            "total": len(self.records) + len(self.insurance),
        }


@dataclass
class SplitPlan:
    buckets: list[DoctorBucket] = field(default_factory=list)
    unassigned: list[ParsedRecord] = field(default_factory=list)
    ambiguous: list[ParsedRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def new_doctors(self) -> list[DoctorBucket]:
        return [bucket for bucket in self.buckets if bucket.is_new]

    @property
    def matched_doctors(self) -> list[DoctorBucket]:
        return [bucket for bucket in self.buckets if bucket.doctor is not None]

    def to_dict(self) -> dict:
        return {
            "buckets": [bucket.to_dict() for bucket in self.buckets],
            "unassigned_count": len(self.unassigned),
            "ambiguous_count": len(self.ambiguous),
            "new_doctors": len(self.new_doctors),
            "matched_doctors": len(self.matched_doctors),
            "warnings": self.warnings,
        }


def _alias_keys(doctor: Doctor) -> set[str]:
    return {key for key in (name_key(alias) for alias in doctor.alias_set()) if key}


def _match_doctor(raw_key: str, doctor_index: list[tuple[Doctor, set[str]]]) -> Doctor | None:
    if not raw_key:
        return None
    for doctor, keys in doctor_index:
        if raw_key in keys:
            return doctor
    # تطبیق نسبی برای القاب/نام‌های ناقص (مثل «محمدی» در برابر «دکتر محمدی»)
    for doctor, keys in doctor_index:
        for key in keys:
            if min(len(key), len(raw_key)) >= 5 and (key in raw_key or raw_key in key):
                return doctor
    return None


def plan_split(his_parsed: ParsedFile, insurance_parsed: ParsedFile, doctors: list[Doctor]) -> SplitPlan:
    """گروه‌بندی ردیف‌های HIS بر اساس پزشک و تخصیص هر ردیف بیمه به گروه درست."""
    doctor_index = [(doctor, _alias_keys(doctor)) for doctor in doctors]
    plan = SplitPlan()
    by_key: dict[str, DoctorBucket] = {}

    for record in his_parsed.records:
        raw_name = (record.doctor_name or "").strip() or UNKNOWN_DOCTOR
        key = name_key(raw_name) or "unknown"
        bucket = by_key.get(key)
        if bucket is None:
            doctor = None if raw_name == UNKNOWN_DOCTOR else _match_doctor(key, doctor_index)
            bucket = DoctorBucket(raw_name=raw_name, key=key, doctor=doctor)
            by_key[key] = bucket
            plan.buckets.append(bucket)
        bucket.records.append(record)

    # اگر چند نام مختلف به یک پزشک برسند، ردیف‌ها در یک پرونده جمع می‌شوند
    merged: dict[tuple, DoctorBucket] = {}
    unique_buckets: list[DoctorBucket] = []
    for bucket in plan.buckets:
        identity = ("doctor", bucket.doctor.id) if bucket.doctor else ("name", bucket.key)
        if identity in merged:
            merged[identity].records.extend(bucket.records)
            by_key[bucket.key] = merged[identity]
        else:
            merged[identity] = bucket
            unique_buckets.append(bucket)
    plan.buckets = unique_buckets

    if not plan.buckets and insurance_parsed.records:
        plan.warnings.append(
            "در فایل HIS هیچ ردیف معتبری برای پزشک مشخص پیدا نشد؛ همه ردیف‌های بیمه در پرونده «بیمه بدون پزشک» ثبت می‌شوند."
        )

    bucket_index: list[tuple[DoctorBucket, set[str]]] = []
    for bucket in plan.buckets:
        keys = {bucket.key} if bucket.key and bucket.key != "unknown" else set()
        if bucket.doctor:
            keys |= _alias_keys(bucket.doctor)
        if keys:
            bucket_index.append((bucket, keys))

    def match_bucket(name: str) -> DoctorBucket | None:
        key = name_key(name)
        if not key:
            return None
        for bucket, keys in bucket_index:
            if key in keys:
                return bucket
        for bucket, keys in bucket_index:
            for candidate in keys:
                if min(len(candidate), len(key)) >= 5 and (candidate in key or key in candidate):
                    return bucket
        return None

    exact: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    by_day: dict[tuple[str, str], set[str]] = defaultdict(set)
    for bucket in plan.buckets:
        for record in bucket.records:
            if not record.patient_key or not record.date:
                continue
            day = record.date.isoformat()
            exact[(record.patient_key, day, record.category)].add(bucket.key)
            by_day[(record.patient_key, day)].add(bucket.key)

    for record in insurance_parsed.records:
        # اگر فایل بیمه ستون نام پزشک دارد، همان ملاک اصلی تخصیص است
        if record.doctor_name:
            bucket = match_bucket(record.doctor_name)
            if bucket is None:
                key = name_key(record.doctor_name) or f"ins:{record.row_number}"
                doctor = None if record.doctor_name == UNKNOWN_DOCTOR else _match_doctor(key, doctor_index)
                bucket = DoctorBucket(raw_name=record.doctor_name, key=key, doctor=doctor)
                plan.buckets.append(bucket)
                keys = {key} if key else set()
                if doctor:
                    keys |= _alias_keys(doctor)
                bucket_index.append((bucket, keys))
            bucket.insurance.append(record)
            continue
        if not record.patient_key or not record.date:
            plan.unassigned.append(record)
            continue
        day = record.date.isoformat()
        candidates = exact.get((record.patient_key, day, record.category), set())
        if not candidates:
            # نوع نسخه بیمه ممکن است نامشخص باشد؛ در این حالت همان بیمار و روز ملاک است
            candidates = by_day.get((record.patient_key, day), set())
        if len(candidates) == 1:
            by_key[next(iter(candidates))].insurance.append(record)
        elif len(candidates) > 1:
            plan.ambiguous.append(record)
        else:
            plan.unassigned.append(record)

    if plan.unassigned:
        plan.warnings.append(
            f"{len(plan.unassigned)} ردیف بیمه به هیچ پزشکی تخصیص نیافت (بیمار/روز در فایل HIS با همان پزشک پیدا نشد)."
        )
    if plan.ambiguous:
        plan.warnings.append(
            f"{len(plan.ambiguous)} ردیف بیمه بین چند پزشک مشترک بود و قابل تخصیص قطعی نبود؛ در پرونده «بیمه بدون پزشک» ثبت می‌شود."
        )
    if plan.new_doctors:
        names = "، ".join(bucket.raw_name for bucket in plan.new_doctors[:5])
        more = " و ..." if len(plan.new_doctors) > 5 else ""
        plan.warnings.append(
            f"{len(plan.new_doctors)} پزشک در فایل هست که در سیستم ثبت نشده است: {names}{more}"
        )
    return plan
