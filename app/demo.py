"""داده‌های نمونه برای نمایش اولیه‌ی داشبورد و گزارش‌ها.

این داده‌ها با برچسب «نمونه» ذخیره می‌شوند و از تنظیمات قابل حذف هستند.
"""
from __future__ import annotations

import random
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from sqlalchemy import select

from .classifier import ServiceClassifier
from .config import TEMP_DIR
from .db import SessionLocal, get_settings, load_catalog
from .jalali import jalali_month_length, jalali_str, jalali_to_gregorian, today_jalali
from .models import Doctor, Run
from .recon_service import analyze_files, persist_run
from .reconcile import ReconOptions

FIRST_NAMES = [
    "علی", "محمد", "رضا", "حسین", "مهدی", "امیر", "سعید", "حمید", "فرهاد", "کاوه",
    "فاطمه", "زهرا", "مریم", "نرگس", "سارا", "الهام", "لیلا", "شیرین", "پروین", "ندا",
]
LAST_NAMES = [
    "احمدی", "محمدی", "رضایی", "حسینی", "کریمی", "موسوی", "جعفری", "صادقی", "قاسمی",
    "نوری", "امینی", "شریفی", "کاظمی", "یوسفی", "عزیزی", "مرادی", "سلطانی", "فرهادی",
]

SERVICE_BY_CATEGORY = {
    "visit": ["ویزیت", "ویزیت پزشک متخصص", "حق ویزیت", "ویزیت مجدد"],
    "drug": ["دارو", "نسخه دارویی", "تحویل دارو"],
    "paraclinic": ["آزمایش خون", "سونوگرافی", "نوار قلب", "رادیوگرافی ریه", "سی‌تی اسکن"],
    "service": ["تزریقات", "پانسمان", "سرم درمانی", "کنترل فشار خون", "واکسیناسیون"],
}
INSURANCE_TYPE = {"visit": "ویزیت", "drug": "دارو", "paraclinic": "پاراکلینیک"}


def _valid_national_code(rng: random.Random) -> str:
    digits = [rng.randint(0, 9) for _ in range(9)]
    while len(set(digits)) == 1:
        digits = [rng.randint(0, 9) for _ in range(9)]
    total = sum(d * (10 - i) for i, d in enumerate(digits))
    rem = total % 11
    check = rem if rem < 2 else 11 - rem
    return "".join(map(str, digits)) + str(check)


def _patients(rng: random.Random, count: int) -> list[dict]:
    patients = []
    used = set()
    for _ in range(count):
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        code = _valid_national_code(rng)
        while code in used:
            code = _valid_national_code(rng)
        used.add(code)
        patients.append({"name": name, "code": code})
    return patients


def _write_columns(path: Path, headers: list[str], rows: list[list], widths: list[int]) -> None:
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    workbook = Workbook()
    sheet = workbook.active
    sheet.sheet_view.rightToLeft = True
    for idx, header in enumerate(headers, start=1):
        cell = sheet.cell(row=1, column=idx, value=header)
        cell.font = Font(name="Tahoma", bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center")
        sheet.column_dimensions[get_column_letter(idx)].width = (
            widths[idx - 1] if idx - 1 < len(widths) else 18
        )
    for r, row in enumerate(rows, start=2):
        for c, value in enumerate(row, start=1):
            sheet.cell(row=r, column=c, value=value)
    workbook.save(path)


def _build_month_data(rng: random.Random, doctor: Doctor, year: int, month: int) -> tuple[list[list], list[list]]:
    """تولید ردیف‌های HIS و بیمه با مغایرت‌های واقع‌گرایانه."""
    patients = _patients(rng, 45)
    days_in_month = jalali_month_length(year, month)
    his_rows: list[list] = []
    insurance_rows: list[list] = []

    day_count = min(days_in_month, 26)
    days = sorted(rng.sample(range(1, days_in_month + 1), day_count))
    for day in days:
        if rng.random() < 0.2:
            continue
        for _ in range(rng.randint(1, 4)):
            patient = rng.choice(patients)
            category = rng.choices(
                ["visit", "drug", "paraclinic"], weights=[0.55, 0.28, 0.17], k=1
            )[0]
            service = rng.choice(SERVICE_BY_CATEGORY[category])
            his_rows.append(
                [patient["name"], f"{day:02d}/{month:02d}", patient["code"], doctor.full_name, service]
            )

            in_insurance = rng.random() > 0.14
            if in_insurance:
                type_text = INSURANCE_TYPE[category]
                if rng.random() < 0.03:
                    type_text = "نسخه الکترونیک"
                insurance_rows.append(
                    [patient["code"], patient["name"], type_text,
                     jalali_str(jalali_to_gregorian(year, month, day))]
                )
            # تکرار در بیمه
            if in_insurance and rng.random() < 0.05:
                insurance_rows.append(
                    [patient["code"], patient["name"], INSURANCE_TYPE[category],
                     jalali_str(jalali_to_gregorian(year, month, day))]
                )

            # خدمات پزشکی (خارج از بسته ویزیت)
            if rng.random() < 0.22:
                his_rows.append(
                    [patient["name"], f"{day:02d}/{month:02d}", patient["code"],
                     doctor.full_name, rng.choice(SERVICE_BY_CATEGORY["service"])]
                )

            # تکرار ویزیت در HIS
            if rng.random() < 0.06:
                his_rows.append(
                    [patient["name"], f"{day:02d}/{month:02d}", patient["code"],
                     doctor.full_name, rng.choice(SERVICE_BY_CATEGORY[category])]
                )

    # چند بیمه‌ی بدون HIS
    for _ in range(rng.randint(2, 5)):
        patient = rng.choice(patients)
        day = rng.choice(days)
        insurance_rows.append(
            [patient["code"], patient["name"], rng.choice(list(INSURANCE_TYPE.values())),
             jalali_str(jalali_to_gregorian(year, month, day))]
        )

    rng.shuffle(his_rows)
    rng.shuffle(insurance_rows)
    return his_rows, insurance_rows


HIS_HEADERS = ["نام و نام خانوادگی", "تاریخ", "کد ملی", "نام پزشک", "خدمت"]
INSURANCE_HEADERS = ["کد ملی بیمار", "نام و نام خانوادگی بیمار", "نوع نسخه", "تاریخ نسخه"]


def seed_demo_run() -> int:
    """ساخت چند پرونده نمونه در اولین اجرا."""
    with SessionLocal() as db:
        existing = db.execute(select(Run).where(Run.is_demo.is_(True)).limit(1)).scalar_one_or_none()
        if existing:
            return 0
        doctors = db.execute(
            select(Doctor).where(Doctor.is_demo.is_(True)).order_by(Doctor.id).limit(4)
        ).scalars().all()
        if not doctors:
            return 0
        settings = get_settings(db)
        classifier = ServiceClassifier(load_catalog(db))
        year, month, _day = today_jalali()
        months = [(year, month), (year, month - 1) if month > 1 else (year - 1, 12)]
        created = 0
        rng = random.Random(20241209)
        comparison = dict(settings.get("comparison", {}))
        options = ReconOptions.from_dict(comparison)

        for doctor_index, doctor in enumerate(doctors):
            for m_index, (y, m) in enumerate(months):
                if doctor_index >= 3 and m_index == 1:
                    continue
                his_rows, insurance_rows = _build_month_data(rng, doctor, y, m)
                suffix = f"{doctor.id}_{y}_{m}"
                his_path = TEMP_DIR / f"demo_his_{suffix}.xlsx"
                insurance_path = TEMP_DIR / f"demo_insurance_{suffix}.xlsx"
                _write_columns(his_path, HIS_HEADERS, his_rows, [24, 12, 14, 26, 22])
                _write_columns(insurance_path, INSURANCE_HEADERS, insurance_rows, [16, 26, 18, 14])
                try:
                    analysis = analyze_files(
                        his_path,
                        insurance_path,
                        year=y,
                        month=m,
                        doctor=doctor,
                        classifier=classifier,
                        options=options,
                    )
                    persist_run(
                        db,
                        doctor=doctor,
                        year=y,
                        month=m,
                        his_temp=his_path,
                        insurance_temp=insurance_path,
                        his_filename=f"his_{doctor.full_name}_{y}_{m:02d}.xlsx",
                        insurance_filename=f"insurance_{doctor.full_name}_{y}_{m:02d}.xlsx",
                        analysis=analysis,
                        options=options,
                        created_by=None,
                        is_demo=True,
                    )
                    created += 1
                finally:
                    his_path.unlink(missing_ok=True)
                    insurance_path.unlink(missing_ok=True)
        return created


def remove_demo_data() -> int:
    with SessionLocal() as db:
        runs = db.execute(select(Run).where(Run.is_demo.is_(True))).scalars().all()
        count = len(runs)
        for run in runs:
            if run.his_path:
                folder = Path(run.his_path).parent
                if folder.exists() and folder.name.startswith("run_"):
                    import shutil

                    shutil.rmtree(folder, ignore_errors=True)
            db.delete(run)
        db.commit()
        return count
