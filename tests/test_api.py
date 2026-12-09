from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from app.main import app

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def make_xlsx(rows) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


HIS_ROWS = [
    ["خدمت", "تاریخ", "کد ملی", "نام بیمار", "نام پزشک"],
    ["ویزیت", "15/09", "0012345678", "علی رضایی", "دکتر آزمون"],
    ["ویزیت", "15/09", "0012345678", "علی رضایی", "دکتر آزمون"],
    ["دارو", "16/09", "0023456789", "مریم احمدی", "دکتر آزمون"],
    ["آزمایش خون", "17/09", "0034567890", "حسن کریمی", "دکتر آزمون"],
    ["تزریقات", "15/09", "0012345678", "علی رضایی", "دکتر آزمون"],
]

INSURANCE_ROWS = [
    ["کد ملی", "نام بیمار", "نوع نسخه", "تاریخ نسخه"],
    ["0012345678", "علی رضایی", "ویزیت", "1404/09/15"],
    ["0012345678", "علی رضایی", "ویزیت", "1404/09/15"],
    ["0023456789", "مریم احمدی", "دارو", "1404/09/16"],
    ["0056789012", "سعید نوری", "ویزیت", "1404/09/19"],
]


def login(client: TestClient):
    response = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    assert response.status_code == 200, response.text
    return response.json()


def test_full_api_flow():
    with TestClient(app) as client:
        bootstrap = login(client)
        assert "settings" in bootstrap
        assert client.get("/api/dashboard").status_code == 200

        doctor_response = client.post(
            "/api/doctors",
            json={"full_name": "دکتر آزمون", "specialty": "پزشک عمومی", "is_active": True},
        )
        assert doctor_response.status_code == 200, doctor_response.text
        doctor_id = doctor_response.json()["doctor"]["id"]

        preview = client.post(
            "/api/recon/preview",
            files={
                "his_file": ("his.xlsx", make_xlsx(HIS_ROWS), XLSX_MIME),
                "insurance_file": ("insurance.xlsx", make_xlsx(INSURANCE_ROWS), XLSX_MIME),
            },
            data={"doctor_id": str(doctor_id), "year": "1404", "month": "9", "options": "{}"},
        )
        assert preview.status_code == 200, preview.text
        preview_data = preview.json()
        assert preview_data["summary"]["matched"] == 2
        assert preview_data["summary"]["his_only"] == 1
        assert preview_data["summary"]["insurance_only"] == 1
        assert preview_data["summary"]["duplicate"] == 2
        assert preview_data["summary"]["service_only"] == 1
        temp_id = preview_data["temp_id"]

        # تحلیل مجدد با نقشه دستی ستون‌ها
        remap = client.post(
            "/api/recon/preview",
            data={
                "doctor_id": str(doctor_id), "year": "1404", "month": "9",
                "mappings": '{"his": {"header_row": 0, "mapping": {"service": 0, "date": 1, "national_code": 2, "patient_name": 3, "doctor_name": 4}},'
                            ' "insurance": {"header_row": 0, "mapping": {"national_code": 0, "patient_name": 1, "prescription_type": 2, "date": 3}}}',
                "temp_id": temp_id,
            },
        )
        assert remap.status_code == 200, remap.text
        assert remap.json()["summary"]["matched"] == 2

        execute = client.post(
            "/api/recon/execute",
            json={"temp_id": temp_id, "options": {}},
        )
        assert execute.status_code == 200, execute.text
        run = execute.json()["run"]
        run_id = run["id"]
        assert run["his_only"] == 1
        assert run["insurance_only"] == 1

        detail = client.get(f"/api/runs/{run_id}")
        assert detail.status_code == 200
        assert detail.json()["type_counts"]["duplicate"]["count"] == 2

        discrepancies = client.get(f"/api/runs/{run_id}/discrepancies?type=mismatch")
        assert discrepancies.status_code == 200
        items = discrepancies.json()["items"]
        assert len(items) == 4

        status_update = client.patch(f"/api/discrepancies/{items[0]['id']}", json={"status": "reviewed"})
        assert status_update.status_code == 200
        assert status_update.json()["item"]["status"] == "reviewed"

        bulk = client.post(
            "/api/discrepancies/bulk-status",
            json={"ids": [item["id"] for item in items[:2]], "status": "resolved"},
        )
        assert bulk.status_code == 200

        records = client.get(f"/api/runs/{run_id}/records?source=his")
        assert records.status_code == 200
        assert records.json()["total"] == 5

        export = client.get(f"/api/runs/{run_id}/export")
        assert export.status_code == 200
        workbook = load_workbook(BytesIO(export.content))
        assert "خلاصه" in workbook.sheetnames
        assert "HIS بدون بیمه" in workbook.sheetnames

        # چهار فایل مستقل
        for part, sheet_name in [
            ("his_only", "HIS بدون بیمه"),
            ("insurance_only", "بیمه بدون HIS"),
            ("matched", "مطابق"),
            ("duplicate", "تکراری"),
        ]:
            part_export = client.get(f"/api/runs/{run_id}/export?part={part}")
            assert part_export.status_code == 200, part_export.text
            part_book = load_workbook(BytesIO(part_export.content))
            assert part_book.sheetnames == [sheet_name], part_book.sheetnames
        assert client.get(f"/api/runs/{run_id}/export?part=bogus").status_code == 400

        runs = client.get("/api/runs?year=1404&month=9")
        assert runs.status_code == 200
        assert runs.json()["total"] >= 1

        # گزارش‌ها
        for key in [
            "top_doctors", "monthly_trend", "category_split", "doctor_month_matrix",
            "match_rate", "top_patients", "review_status", "his_vs_insurance",
            "weekday", "monthly_performance",
        ]:
            report = client.get(f"/api/reports/{key}?year=1404")
            assert report.status_code == 200, f"{key}: {report.text}"
            assert "rows" in report.json()
            report_export = client.get(f"/api/reports/{key}/export?year=1404")
            assert report_export.status_code == 200
            load_workbook(BytesIO(report_export.content))

        dashboard = client.get("/api/dashboard?year=1404").json()
        assert dashboard["kpis"]["runs_year"] >= 1

        # کاتالوگ
        created = client.post("/api/catalog", json={"name": "خدمت آزمایشی", "category": "service"})
        assert created.status_code == 200
        classify = client.post("/api/catalog/classify", json={"text": "سونوگرافی"})
        assert classify.json()["category"] == "paraclinic"
        bulk_catalog = client.post(
            "/api/catalog/bulk",
            json={"items": [{"name": "ویزیت شبانه", "category": "visit"}]},
        )
        assert bulk_catalog.status_code == 200
        assert bulk_catalog.json()["created"] == 1

        # کاربران
        new_user = client.post(
            "/api/users",
            json={"username": "hesabdar", "full_name": "کارشناس حسابداری", "password": "test1234",
                  "role": "accountant", "permissions": ["dashboard.view", "recon.view"]},
        )
        assert new_user.status_code == 200, new_user.text
        user_id = new_user.json()["user"]["id"]
        assert client.put(f"/api/users/{user_id}", json={"is_active": False}).status_code == 200
        assert client.post(f"/api/users/{user_id}/reset-password", json={"new_password": "test5678"}).status_code == 200

        # تنظیمات
        assert client.put("/api/settings", json={"general": {"theme": "unknown-theme"}}).status_code == 400
        saved = client.put("/api/settings", json={"general": {"theme": "indigo"}})
        assert saved.status_code == 200
        assert saved.json()["settings"]["general"]["theme"] == "indigo"

        # قالب‌ها
        assert client.get("/api/templates/his").status_code == 200
        assert client.get("/api/templates/insurance").status_code == 200

        # پشتیبان‌گیری و بازگردانی
        backup = client.post("/api/backups", json={"note": "تست"})
        assert backup.status_code == 200, backup.text
        backup_id = backup.json()["backup"]["id"]
        download = client.get(f"/api/backups/{backup_id}/download")
        assert download.status_code == 200
        assert download.headers["content-type"] == "application/zip"

        # یک پزشک جدید بسازیم و سپس بازگردانی کنیم؛ باید حذف شود
        extra = client.post("/api/doctors", json={"full_name": "دکتر موقت"})
        assert extra.status_code == 200
        restore = client.post(f"/api/backups/{backup_id}/restore", json={})
        assert restore.status_code == 200, restore.text
        doctors_now = client.get("/api/doctors?page_size=300").json()["items"]
        assert all(doctor["full_name"] != "دکتر موقت" for doctor in doctors_now)

        # توکن نشست پس از بازگردانی همچنان معتبر است
        assert client.get("/api/auth/me").status_code == 200

        # آدیت
        assert client.get("/api/audit").status_code == 200

        # خروج
        assert client.post("/api/auth/logout").status_code == 200
        assert client.get("/api/auth/me").status_code == 401


def test_login_required():
    with TestClient(app) as client:
        assert client.get("/api/runs").status_code == 401
        assert client.get("/api/meta").status_code == 200
        bad = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
        assert bad.status_code == 401


def test_permissions_enforced():
    with TestClient(app) as client:
        login(client)
        created = client.post(
            "/api/users",
            json={"username": "viewer1", "full_name": "بیننده", "password": "viewer123", "role": "viewer"},
        )
        assert created.status_code == 200
        client.post("/api/auth/logout")
        login_viewer = client.post("/api/auth/login", json={"username": "viewer1", "password": "viewer123"})
        assert login_viewer.status_code == 200
        assert client.get("/api/users").status_code == 403
        assert client.get("/api/dashboard").status_code == 200
        assert client.post("/api/recon/preview").status_code == 403


def test_profile_and_password_change():
    with TestClient(app) as client:
        login(client)
        profile = client.put(
            "/api/auth/profile",
            json={"full_name": "مدیر سامانه", "phone": "09120000000"},
        )
        assert profile.status_code == 200, profile.text
        assert profile.json()["user"]["full_name"] == "مدیر سامانه"
        assert profile.json()["user"]["phone"] == "09120000000"

        wrong = client.post(
            "/api/auth/change-password",
            json={"current_password": "wrong-pass", "new_password": "newpass123"},
        )
        assert wrong.status_code == 400

        changed = client.post(
            "/api/auth/change-password",
            json={"current_password": "admin123", "new_password": "newpass123"},
        )
        assert changed.status_code == 200, changed.text
        client.post("/api/auth/logout")
        old_login = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
        assert old_login.status_code == 401
        new_login = client.post("/api/auth/login", json={"username": "admin", "password": "newpass123"})
        assert new_login.status_code == 200
        revert = client.post(
            "/api/auth/change-password",
            json={"current_password": "newpass123", "new_password": "admin123"},
        )
        assert revert.status_code == 200
