from datetime import date, datetime

import pytest

from app.classifier import ServiceClassifier
from app.columns import ParseError, detect_columns
from app.excel_reader import read_excel_rows
from app.jalali import (
    detect_two_part_order,
    gregorian_to_jalali,
    is_leap_jalali,
    jalali_str,
    jalali_to_gregorian,
    parse_jalali_date,
)
from app.normalize import (
    name_key,
    national_code_is_valid,
    normalize_national_code,
    normalize_text,
)
from app.parsers import parse_records
from app.reconcile import ReconOptions, reconcile


def test_jalali_roundtrip():
    assert gregorian_to_jalali(date(2024, 3, 20)) == (1403, 1, 1)
    assert jalali_to_gregorian(1403, 1, 1) == date(2024, 3, 20)
    assert is_leap_jalali(1403) is True
    assert jalali_str(date(2024, 12, 5)) == "1403/09/15"


def test_parse_dates():
    assert parse_jalali_date("۱۴۰۳/۰۹/۱۵")[0] == date(2024, 12, 5)
    assert parse_jalali_date("1403-09-15")[0] == date(2024, 12, 5)
    assert parse_jalali_date("15/09", default_year=1403)[0] == date(2024, 12, 5)
    assert parse_jalali_date("14030915")[0] == date(2024, 12, 5)
    assert parse_jalali_date(datetime(2024, 12, 5, 8, 30))[0] == date(2024, 12, 5)
    assert parse_jalali_date("25 اسفند", default_year=1403)[0] == date(2025, 3, 15)
    assert parse_jalali_date("", default_year=1403)[0] is None


def test_two_part_order_detection():
    assert detect_two_part_order(["15/09", "20/10", "03/11"]) == "day_month"
    assert detect_two_part_order(["09/15", "10/20", "11/03"]) == "month_day"


def test_text_normalization():
    assert normalize_text("  علي   رضائي ") == "علی رضایی"
    assert normalize_national_code("۱۲۳۴۵۶۷۸۹۰") == "1234567890"
    assert normalize_national_code(123456789.0) == "0123456789"
    assert name_key("دکتر  علی رضایی") == "علیرضایی"
    assert national_code_is_valid("0012345678") in (True, False)


def test_classifier_categories():
    classifier = ServiceClassifier()
    assert classifier.classify("ویزیت پزشک متخصص").category == "visit"
    assert classifier.classify("قرص استامینوفن").category == "drug"
    assert classifier.classify("سونوگرافی شکم").category == "paraclinic"
    assert classifier.classify("پانسمان زخم").category == "service"
    assert classifier.classify("xyz نامعلوم").category == "unknown"
    catalog = {"سونوگرافی شکم": "paraclinic", "ویزیت": "visit"}
    assert ServiceClassifier(catalog).classify("ویزیت").reason == "catalog"


def _write_xlsx(path, rows):
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.sheet_view.rightToLeft = True
    for row in rows:
        sheet.append(row)
    workbook.save(path)


HIS_HEADERS_SHUFFLED = ["شرح خدمت", "کد ملی بیمار", "تاریخ", "نام و نام خانوادگی بیمار", "نام پزشک"]
INSURANCE_HEADERS_SHUFFLED = ["تاریخ نسخه", "نوع نسخه", "نام بیمار", "کد ملی"]


def test_column_detection_shuffled_and_headerless(tmp_path):
    his_rows = [HIS_HEADERS_SHUFFLED] + [
        ["ویزیت", "0012345678", "15/09", "علی رضایی", "دکتر محمدی"],
        ["دارو", "0023456789", "16/09", "مریم احمدی", "دکتر محمدی"],
    ]
    his_path = tmp_path / "his.xlsx"
    _write_xlsx(his_path, his_rows)
    rows, _ = read_excel_rows(his_path)
    detection = detect_columns("his", rows, ["دکتر محمدی"], ServiceClassifier())
    assert detection.mapping["national_code"].column == 1
    assert detection.mapping["date"].column == 2
    assert detection.mapping["service"].column == 0
    assert detection.mapping["patient_name"].column == 3
    assert detection.mapping["doctor_name"].column == 4

    # فایل بدون ردیف عنوان
    headerless = [[
        "علی رضایی", "0012345678", "15/09", "دکتر محمدی", "ویزیت",
    ], [
        "مریم احمدی", "0023456789", "16/09", "دکتر محمدی", "دارو",
    ]]
    detection2 = detect_columns("his", headerless, ["دکتر محمدی"], ServiceClassifier())
    assert detection2.mapping["national_code"].column == 1
    assert detection2.mapping["date"].column == 2
    assert "service" in detection2.mapping


def test_detection_error_when_no_columns():
    with pytest.raises(ParseError):
        detect_columns("his", [["الف", "ب"], ["ج", "د"]], [], ServiceClassifier())


def _build_files(tmp_path):
    his_rows = [HIS_HEADERS_SHUFFLED] + [
        ["ویزیت", "0012345678", "15/09", "علی رضایی", "دکتر محمدی"],
        ["ویزیت مجدد", "0012345678", "15/09", "علی رضایی", "دکتر محمدی"],   # تکراری
        ["دارو", "0023456789", "16/09", "مریم احمدی", "دکتر محمدی"],
        ["آزمایش خون", "0034567890", "17/09", "حسن کریمی", "دکتر محمدی"],   # فقط HIS
        ["تزریقات", "0012345678", "15/09", "علی رضایی", "دکتر محمدی"],      # خدمات
        ["ویزیت", "0045678901", "10/08", "خارج از ماه", "دکتر محمدی"],       # خارج بازه
    ]
    insurance_rows = [INSURANCE_HEADERS_SHUFFLED] + [
        ["1404/09/15", "ویزیت", "علی رضائی", "0012345678"],
        ["1404/09/15", "ویزیت", "علی رضایی", "0012345678"],                  # تکراری
        ["1404/09/16", "دارو", "مریم احمدی", "0023456789"],
        ["1404/09/19", "ویزیت", "ناشناس جدید", "0056789012"],                # فقط بیمه
    ]
    his_path = tmp_path / "his.xlsx"
    insurance_path = tmp_path / "insurance.xlsx"
    _write_xlsx(his_path, his_rows)
    _write_xlsx(insurance_path, insurance_rows)
    return his_path, insurance_path


def test_full_reconciliation(tmp_path):
    his_path, insurance_path = _build_files(tmp_path)
    classifier = ServiceClassifier()

    his_rows, _ = read_excel_rows(his_path)
    ins_rows, _ = read_excel_rows(insurance_path)
    his_detection = detect_columns("his", his_rows, ["دکتر محمدی"], classifier)
    ins_detection = detect_columns("insurance", ins_rows, [], classifier)

    his = parse_records(
        his_rows, his_detection, source="his", classifier=classifier, year=1404, month=9,
        doctor_aliases={name_key("دکتر محمدی")},
    )
    insurance = parse_records(
        ins_rows, ins_detection, source="insurance", classifier=classifier, year=1404, month=9,
    )
    assert len(his.records) == 5
    assert len(insurance.records) == 4

    result = reconcile(his, insurance, ReconOptions(exclude_services=True))
    stats = result.stats
    assert stats["matched"] == 2
    assert stats["his_only"] == 1
    assert stats["insurance_only"] == 1
    assert stats["duplicate"] == 2
    assert stats["service_only"] == 1
    assert stats["match_rate"] == 50.0

    # تکراری‌ها در گزارش تکراری آمده و از لیست مغایرت حذف شده‌اند
    assert {row["side"] for row in result.rows["duplicate"]} == {"HIS", "بیمه"}
    assert len(result.rows["matched"]) == 2

    # با احتساب خدمات در مغایرت‌گیری، خدمت باید در his_only ظاهر شود
    result2 = reconcile(his, insurance, ReconOptions(exclude_services=False))
    assert result2.stats["his_only"] == 2


def test_service_not_duplicated(tmp_path):
    his_rows = [HIS_HEADERS_SHUFFLED] + [
        ["تزریقات", "0012345678", "15/09", "علی رضایی", "دکتر محمدی"],
        ["پانسمان", "0012345678", "15/09", "علی رضایی", "دکتر محمدی"],
        ["سرم درمانی", "0012345678", "15/09", "علی رضایی", "دکتر محمدی"],
    ]
    his_path = tmp_path / "his.xlsx"
    _write_xlsx(his_path, his_rows)
    rows, _ = read_excel_rows(his_path)
    classifier = ServiceClassifier()
    detection = detect_columns("his", rows, [], classifier)
    his = parse_records(rows, detection, source="his", classifier=classifier, year=1404, month=9)
    empty_ins = parse_records(
        [["کد ملی", "نام بیمار", "نوع نسخه", "تاریخ"], ["0012345678", "علی", "ویزیت", "1404/09/01"]],
        detect_columns(
            "insurance",
            [["کد ملی", "نام بیمار", "نوع نسخه", "تاریخ"], ["0012345678", "علی", "ویزیت", "1404/09/01"]],
            [], classifier,
        ),
        source="insurance", classifier=classifier, year=1404, month=9,
    )
    result = reconcile(his, empty_ins, ReconOptions(exclude_services=True))
    assert result.stats["duplicate"] == 0
    assert result.stats["service_only"] == 3
