"""تست ستون‌های مالی، تفکیک کامل ماه و گزارش‌های مالی."""
import uuid
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.db import migrate_schema
from app.main import app
from tests.test_api import XLSX_MIME, login, make_xlsx


def _rows(suffix: str):
    doctor_a = f"دکتر مالی الف {suffix}"
    doctor_b = f"دکتر مالی ب {suffix}"
    doctor_c = f"دکتر مالی ج {suffix}"
    his = [
        ["نام پزشک", "نام و نام خانوادگی بیمار", "کد ملی بیمار", "تاریخ ویزیت", "نوع خدمت",
         "مبلغ تعرفه", "مبلغ سهم بیمار", "مبلغ سهم سازمان"],
        [doctor_a, "بیمار یک", "0011111111", "12/06", "ویزیت", 3000000, 600000, 2400000],
        [doctor_a, "بیمار دو", "0022222222", "13/06", "ویزیت", 2000000, 400000, 1600000],
        [doctor_b, "بیمار شش", "0066666666", "17/06", "تزریقات", 700000, 200000, 500000],
        [doctor_a, "بیمار پنج", "0055555555", "16/06", "ویزیت", 2500000, 500000, 2000000],
        [doctor_a, "بیمار پنج", "0055555555", "16/06", "ویزیت", 2500000, 500000, 2000000],
    ]
    insurance = [
        ["نام پزشک", "نام و نام خانوادگی بیمار", "کد ملی بیمار", "تاریخ ویزیت", "نوع خدمت", "کد رهگیری"],
        [doctor_a, "بیمار یک", "0011111111", "1402/06/12", "ویزیت", "TRK-1001"],
        [doctor_b, "بیمار سه", "0033333333", "1402/06/14", "ویزیت", "TRK-1002"],
        [doctor_c, "بیمار چهار", "0044444444", "1402/06/15", "ویزیت", "TRK-1003"],
        [doctor_a, "بیمار پنج", "0055555555", "1402/06/16", "ویزیت", "TRK-1004"],
    ]
    return doctor_a, doctor_b, doctor_c, his, insurance


def test_full_month_split_with_financial_columns():
    suffix = uuid.uuid4().hex[:5]
    doctor_a, doctor_b, doctor_c, his, insurance = _rows(suffix)

    with TestClient(app) as client:
        login(client)
        for name in (doctor_a, doctor_b):
            created = client.post("/api/doctors", json={"full_name": name, "is_active": True})
            assert created.status_code == 200, created.text
        preview = client.post(
            "/api/recon/preview",
            files={
                "his_file": ("his_fin.xlsx", make_xlsx(his), XLSX_MIME),
                "insurance_file": ("ins_fin.xlsx", make_xlsx(insurance), XLSX_MIME),
            },
            data={
                "doctor_id": "0", "year": "1402", "month": "6", "split_doctors": "1",
                "options": '{"auto_create_doctors": true, "auto_learn_services": true}',
            },
        )
        assert preview.status_code == 200, preview.text
        data = preview.json()
        assert data["split_doctors"] is True
        assert data["summary"]["his_rows"] == 5
        assert data["summary"]["insurance_rows"] == 4
        assert data["summary"]["doctors"] == 3
        assert data["summary"]["new_doctors"] == 1
        assert data["summary"]["lost_amount"] == 4100000
        assert data["summary"]["his_amount_total"] == 8500000
        assert data["summary"]["paid_amount"] == 4400000
        assert data["summary"]["match_rate"] == 40.0
        # تشخیص ستون‌های مالی از عنوان‌های فارسی
        mapping = data["his"]["mapping"]
        assert mapping["tariff_amount"]["header"] == "مبلغ تعرفه"
        assert mapping["organization_share"]["header"] == "مبلغ سهم سازمان"
        assert data["insurance"]["mapping"]["tracking_code"]["header"] == "کد رهگیری"
        assert data["insurance"]["mapping"]["doctor_name"]["header"] == "نام پزشک"

        execute = client.post(
            "/api/recon/execute",
            json={"temp_id": data["temp_id"], "options": {"auto_create_doctors": True}},
        )
        assert execute.status_code == 200, execute.text
        result = execute.json()
        assert len(result["runs"]) == 3
        by_name = {item["run"]["doctor_name"]: item for item in result["runs"]}
        run_a = next(item for name, item in by_name.items() if doctor_a.replace("دکتر ", "") in name)
        run_b = next(item for name, item in by_name.items() if doctor_b.replace("دکتر ", "") in name)
        run_c = next(item for name, item in by_name.items() if doctor_c.replace("دکتر ", "") in name)

        assert run_a["summary"]["financial"]["lost_organization_share"] == 3600000
        assert run_a["summary"]["financial"]["matched_organization_share"] == 4400000
        assert run_a["summary"]["duplicate"] == 1
        assert run_b["summary"]["financial"]["lost_organization_share"] == 500000
        assert run_b["summary"]["financial"]["service_organization_share"] == 500000
        assert run_c["insurance_rows"] == 1
        assert run_c["his_rows"] == 0
        assert run_c["summary"]["insurance_only"] == 1

        # جزئیات مغایرت شامل سهم سازمان و کد رهگیری
        detail = client.get(f"/api/runs/{run_a['run']['id']}/discrepancies?type=mismatch").json()
        assert detail["items"]
        for item in detail["items"]:
            assert "organization_share" in item and "insurance_tracking_code" in item
        detail_b = client.get(f"/api/runs/{run_b['run']['id']}/discrepancies?type=mismatch").json()
        insurance_item = next(item for item in detail_b["items"] if item["type"] == "insurance_only")
        assert insurance_item["insurance_tracking_code"] == "TRK-1002"

        # خروجی مالی مستقل
        export = client.get(f"/api/runs/{run_a['run']['id']}/export?part=financial")
        assert export.status_code == 200, export.text
        workbook = load_workbook(BytesIO(export.content))
        sheet = workbook.active
        rows = list(sheet.iter_rows(values_only=True))
        header = next((list(row) for row in rows if "سهم سازمان" in row), [])
        assert "سهم سازمان" in header
        assert "کد رهگیری بیمه" in header

        full = client.get(f"/api/runs/{run_a['run']['id']}/export")
        assert full.status_code == 200
        assert "حسابرسی مالی" in load_workbook(BytesIO(full.content)).sheetnames

        # گزارش‌های مالی
        for key in ("financial_loss", "financial_monthly", "financial_details"):
            report = client.get(f"/api/reports/{key}?year=1402&month=6")
            assert report.status_code == 200, f"{key}: {report.text}"
            payload = report.json()
            assert payload["rows"]
            assert payload["period_label"]
            report_export = client.get(f"/api/reports/{key}/export?year=1402&month=6")
            assert report_export.status_code == 200
            load_workbook(BytesIO(report_export.content))

        loss = client.get("/api/reports/financial_loss?year=1402&month=6").json()
        assert any(row["lost"] >= 3600000 for row in loss["rows"])
        details = client.get("/api/reports/financial_details?year=1402&month=6").json()
        assert sum(row["organization_share"] for row in details["rows"]) >= 4100000

        dashboard = client.get("/api/dashboard?year=1402").json()
        assert dashboard["kpis"]["lost_amount_year"] >= 4100000
        assert "financial" in dashboard["charts"]

        catalog = client.get("/api/reports").json()
        assert len(catalog["items"]) == 13


def test_migrate_schema_is_idempotent():
    migrate_schema()
    migrate_schema()


def test_to_number_accepts_persian_money_text():
    from app.normalize import to_number

    assert to_number("۲٬۵۰۰٬۰۰۰ ریال") == 2500000
    assert to_number("۱٫۵") == 1.5
    assert to_number("") is None


def test_period_mismatch_points_to_real_month_and_tolerant_mode():
    """خطای دوره باید ماه واقعی فایل را بگوید و با خاموش‌کردن فیلتر دوره، ردیف‌ها خوانده شوند."""
    import pytest

    from app.classifier import ServiceClassifier
    from app.columns import ParseError, detect_columns
    from app.parsers import parse_records

    rows = [
        ["کد ملی بیمار", "نام و نام خانوادگی بیمار", "تاریخ ویزیت", "نام پزشک", "نوع خدمت"],
        ["0011111111", "بیمار دوره", "12/06", "دکتر دوره", "ویزیت"],
    ]
    classifier = ServiceClassifier()
    detection = detect_columns("his", rows, [], classifier)
    with pytest.raises(ParseError) as error:
        parse_records(
            rows, detection, source="his", classifier=classifier,
            year=1402, month=7, filter_period=True,
        )
    assert "شهریور" in error.value.message
    assert "مهر" in error.value.detail

    parsed = parse_records(
        rows, detection, source="his", classifier=classifier,
        year=1402, month=7, filter_period=False,
    )
    assert len(parsed.records) == 1
