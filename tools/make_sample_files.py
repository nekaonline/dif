#!/usr/bin/env python3
"""ساخت فایل‌های نمونه‌ی HIS و بیمه برای آزمایش سامانه.

مثال:
    python tools/make_sample_files.py
    python tools/make_sample_files.py --year 1404 --month 9 --patients 80 --out samples
    python tools/make_sample_files.py --doctor "دکتر رضایی"   # فقط برای آزمایش تک‌پزشک
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402

from app.jalali import jalali_month_length, today_jalali  # noqa: E402

FIRST_NAMES = [
    "علی", "مریم", "حسن", "زهرا", "محمد", "فاطمه", "رضا", "سارا", "امیر", "نرگس",
    "حسین", "لیلا", "مهدی", "الهام", "سعید", "پریسا", "کاظم", "شیرین", "بابک", "مینا",
    "یاسر", "هدیه", "فرهاد", "سمیرا", "جواد", "اعظم", "کامران", "نازنین", "بهروز", "سمانه",
]
LAST_NAMES = [
    "رضایی", "احمدی", "کریمی", "محمدی", "حسینی", "موسوی", "نوری", "صادقی", "مرادی", "جعفری",
    "قاسمی", "رفیعی", "شریفی", "کاظمی", "هاشمی", "اکبری", "فرهادی", "یزدانی", "طاهری", "سلطانی",
]
DOCTORS = ["دکتر محمدی", "دکتر رضایی", "دکتر احمدی"]

VISITS = ["ویزیت پزشک عمومی", "ویزیت پزشک متخصص", "ویزیت اورژانس", "ویزیت شبانه"]
DRUGS = ["قرص استامینوفن", "کپسول آموکسی سیلین", "شربت سرماخوردگی", "آمپول دیکلوفناک", "قرص متفورمین"]
PARACLINIC = ["آزمایش خون", "آزمایش ادرار", "سونوگرافی شکم", "رادیوگرافی قفسه سینه", "نوار قلب"]
SERVICES = ["تزریقات", "پانسمان زخم", "سرم درمانی", "بخیه", "گچ‌گیری"]

INSURANCE_VISIT = ["ویزیت", "ویزیت پزشک", "ویزیت عمومی"]
INSURANCE_DRUG = ["دارو", "نسخه دارویی"]
INSURANCE_PARACLINIC = ["پاراکلینیک", "آزمایش", "تصویربرداری"]

# (مبلغ تعرفه، سهم بیمار) به ریال برای هر دسته
TARIFFS = {
    "visit": (2_500_000, 500_000),
    "drug": (600_000, 120_000),
    "paraclinic": (900_000, 180_000),
    "service": (400_000, 80_000),
}


def national_code(seed: int) -> str:
    """کد ملی ۱۰ رقمی با رقم کنترل معتبر."""
    random.seed(seed)
    digits = [random.randint(0, 9) for _ in range(9)]
    remainder = sum(d * (10 - i) for i, d in enumerate(digits)) % 11
    check = remainder if remainder < 2 else 11 - remainder
    digits.append(check)
    return "".join(str(d) for d in digits)


def build_patients(count: int) -> list[dict]:
    patients = []
    for index in range(count):
        name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
        patients.append({"name": name, "code": national_code(index + 1)})
    return patients


def main() -> None:
    today_year, today_month, _ = today_jalali()
    parser = argparse.ArgumentParser(description="ساخت فایل نمونه HIS و بیمه")
    parser.add_argument("--year", type=int, default=today_year, help="سال شمسی")
    parser.add_argument("--month", type=int, default=today_month, help="ماه شمسی")
    parser.add_argument("--patients", type=int, default=60, help="تعداد بیماران")
    parser.add_argument("--out", default="samples", help="پوشه خروجی")
    parser.add_argument("--seed", type=int, default=7, help="بذر تصادفی برای تکرارپذیری")
    parser.add_argument("--doctor", default=None, help="اختیاری: فایل بیمه فقط برای همین پزشک ساخته شود")
    args = parser.parse_args()

    random.seed(args.seed)
    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = BASE_DIR / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    days_in_month = jalali_month_length(args.year, args.month)
    patients = build_patients(args.patients)

    his_rows = []
    insurance_rows = []

    for _ in range(args.patients * 2):
        patient = random.choice(patients)
        day = random.randint(1, days_in_month)
        doctor = random.choice(DOCTORS)
        category = random.choices(
            ["visit", "drug", "paraclinic", "service"], weights=[45, 30, 20, 12]
        )[0]
        if category == "visit":
            service = random.choice(VISITS)
            insurance_type = random.choice(INSURANCE_VISIT)
        elif category == "drug":
            service = random.choice(DRUGS)
            insurance_type = random.choice(INSURANCE_DRUG)
        elif category == "paraclinic":
            service = random.choice(PARACLINIC)
            insurance_type = random.choice(INSURANCE_PARACLINIC)
        else:
            service = random.choice(SERVICES)
            insurance_type = None

        date_text = f"{day:02d}/{args.month:02d}"
        tariff, patient_share = TARIFFS[category]
        his_rows.append([
            doctor, patient["name"], patient["code"], date_text, service,
            tariff, patient_share, tariff - patient_share,
        ])

        # به‌صورت پیش‌فرض فایل بیمه همهٔ پزشکان را دارد تا «تفکیک خودکار» آزمایش شود.
        if args.doctor and doctor != args.doctor:
            continue

        # ۱۲٪ ردیف‌ها فقط در HIS هستند (در بیمه ثبت نشده‌اند)
        if random.random() < 0.12:
            continue

        full_date = f"{args.year}/{args.month:02d}/{day:02d}"
        tracking = f"TRK-{len(insurance_rows) + 1:06d}"
        if insurance_type is None:
            # خدمات پزشکی در بیمه معادل نسخه ندارند؛ در برخی موارد به‌صورت «خدمات» ثبت می‌شوند
            if random.random() < 0.5:
                insurance_rows.append([
                    doctor, patient["name"], patient["code"], full_date, "خدمات", tracking,
                ])
            continue
        insurance_rows.append([
            doctor, patient["name"], patient["code"], full_date, insurance_type, tracking,
        ])

        # ۷٪ رکوردهای تکراری در هر دو سمت
        if random.random() < 0.07:
            his_rows.append([
                doctor, patient["name"], patient["code"], date_text, service,
                tariff, patient_share, tariff - patient_share,
            ])
        if random.random() < 0.05:
            insurance_rows.append([
                doctor, patient["name"], patient["code"], full_date, insurance_type,
                f"{tracking}-D",
            ])

    # چند ردیف فقط بیمه‌ای (در HIS نیستند)
    for _ in range(max(3, args.patients // 12)):
        patient = random.choice(patients)
        day = random.randint(1, days_in_month)
        insurance_rows.append([
            args.doctor or random.choice(DOCTORS), patient["name"], patient["code"],
            f"{args.year}/{args.month:02d}/{day:02d}", random.choice(INSURANCE_VISIT),
            f"TRK-EXTRA-{_ + 1:04d}",
        ])

    random.shuffle(his_rows)
    random.shuffle(insurance_rows)

    his_path = out_dir / f"his-{args.year}-{args.month:02d}.xlsx"
    insurance_path = out_dir / f"insurance-{args.year}-{args.month:02d}.xlsx"

    write_sheet(
        his_path,
        ["نام پزشک", "نام و نام خانوادگی بیمار", "کد ملی بیمار", "تاریخ ویزیت",
         "نوع خدمت", "مبلغ تعرفه", "مبلغ سهم بیمار", "مبلغ سهم سازمان"],
        his_rows,
        title="گزارش ویزیت‌های HIS",
        widths=[22, 24, 16, 13, 28, 16, 16, 18],
    )
    write_sheet(
        insurance_path,
        ["نام پزشک", "نام و نام خانوادگی بیمار", "کد ملی بیمار", "تاریخ ویزیت",
         "نوع خدمت", "کد رهگیری"],
        insurance_rows,
        title="گزارش ویزیت‌های بیمه",
        widths=[22, 24, 16, 16, 20, 18],
    )

    print(f"فایل HIS ساخته شد: {his_path}  ({len(his_rows)} ردیف)")
    print(f"فایل بیمه ساخته شد: {insurance_path}  ({len(insurance_rows)} ردیف)")
    print("در سامانه سال/ماه را روی "
          f"{args.year}/{args.month:02d} تنظیم کنید، «همهٔ پزشکان فایل — تفکیک خودکار» را انتخاب و "
          "این دو فایل را بارگذاری کنید.")


def write_sheet(path: Path, headers: list[str], rows: list[list], title: str, widths: list[int]) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.sheet_view.rightToLeft = True
    sheet.sheet_properties.tabColor = "0F766E"

    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    title_cell = sheet.cell(row=1, column=1, value=title)
    title_cell.font = Font(name="Tahoma", size=13, bold=True, color="0F172A")
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    sheet.row_dimensions[1].height = 26

    fill = PatternFill("solid", fgColor="0F766E")
    for index, header in enumerate(headers, start=1):
        cell = sheet.cell(row=2, column=index, value=header)
        cell.font = Font(name="Tahoma", size=10, bold=True, color="FFFFFF")
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row_index, row in enumerate(rows, start=3):
        for column_index, value in enumerate(row, start=1):
            cell = sheet.cell(row=row_index, column=column_index, value=value)
            cell.font = Font(name="Tahoma", size=9)
            cell.alignment = Alignment(horizontal="center" if column_index != 1 else "right", vertical="center")

    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[sheet.cell(row=2, column=index).column_letter].width = width

    sheet.freeze_panes = "A3"
    workbook.save(path)


if __name__ == "__main__":
    main()
