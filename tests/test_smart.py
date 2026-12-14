"""رفتار هوشمند: تفکیک فایل چندپزشکی و یادگیری خودکار خدمات جدید."""
import uuid

from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.main import app
from tests.test_api import XLSX_MIME, login, make_xlsx


def _login(client: TestClient):
    login(client)


def test_split_multidoctor_file_and_auto_learning():
    suffix = uuid.uuid4().hex[:5]
    doctor_a = f"دکتر هوشمند الف {suffix}"
    doctor_b = f"هوشمند ب {suffix}"
    doctor_new = f"دکتر تازه وارد {suffix}"
    learned_service = f"ویزیت هوشمند {suffix}"
    his_rows = [
        ["کد ملی", "نام بیمار", "تاریخ", "نام پزشک", "خدمت"],
        ["0011111111", "علی هوشمند", "10/02", doctor_a, learned_service],
        ["0022222222", "مریم هوشمند", "11/02", doctor_b, "ویزیت"],
        ["0033333333", "حسن هوشمند", "12/02", doctor_new, "خدمت ناشناخته ایکس"],
        ["0044444444", "زهرا هوشمند", "13/02", doctor_a, "ویزیت"],
    ]
    insurance_rows = [
        ["کد ملی", "نام بیمار", "نوع نسخه", "تاریخ نسخه"],
        ["0011111111", "علی هوشمند", "ویزیت", "1402/02/10"],
        ["0022222222", "مریم هوشمند", "ویزیت", "1402/02/11"],
        ["0044444444", "زهرا هوشمند", "ویزیت", "1402/02/13"],
        ["0055555555", "سعید هوشمند", "ویزیت", "1402/02/14"],
    ]

    with TestClient(app) as client:
        login(client)
        for name in (doctor_a, f"دکتر هوشمند ب {suffix}"):
            response = client.post("/api/doctors", json={"full_name": name, "is_active": True})
            assert response.status_code == 200, response.text

        preview = client.post(
            "/api/recon/preview",
            files={
                "his_file": ("his_smart.xlsx", make_xlsx(his_rows), XLSX_MIME),
                "insurance_file": ("insurance_smart.xlsx", make_xlsx(insurance_rows), XLSX_MIME),
            },
            data={
                "doctor_id": "0", "year": "1402", "month": "2", "split_doctors": "1",
                "options": '{"auto_learn_services": true, "auto_create_doctors": true}',
            },
        )
        assert preview.status_code == 200, preview.text
        data = preview.json()
        assert data["split_doctors"] is True
        assert data["summary"]["new_doctors"] == 1
        assert data["summary"]["doctors"] == 3
        assert data["summary"]["unassigned_insurance"] == 1
        assert any(learned_service == item["name"] for item in data["learned_services"])
        assert any(item["is_new"] and suffix in item["raw_name"] for item in data["doctors"])
        # در پیش‌نمایش هیچ خدمتی به کاتالوگ اضافه نمی‌شود
        catalog_before = client.get(f"/api/catalog?q={learned_service}").json()
        assert catalog_before["total"] == 0

        execute = client.post(
            "/api/recon/execute",
            json={
                "temp_id": data["temp_id"],
                "options": {"auto_learn_services": True, "auto_create_doctors": True},
                "split_doctors": True,
            },
        )
        assert execute.status_code == 200, execute.text
        result = execute.json()
        assert result["split_doctors"] is True
        assert len(result["runs"]) == 4  # سه پزشک + پرونده بیمه بدون پزشک
        names = [run["run"]["doctor_name"] for run in result["runs"]]
        assert any(doctor_a.replace("دکتر ", "") in name for name in names)
        assert any(suffix in name for name in names)
        assert "بیمه بدون پزشک" in names
        assert any(suffix in name for name in result["created_doctors"])

        # هر پزشک فقط ردیف‌های خودش را دارد
        for item in result["runs"]:
            if doctor_a.replace("دکتر ", "") in item["run"]["doctor_name"]:
                assert item["his_rows"] == 2
                assert item["insurance_rows"] == 2
            if "تازه وارد" in item["run"]["doctor_name"]:
                assert suffix in item["run"]["doctor_name"]
                assert item["his_rows"] == 1
                assert item["insurance_rows"] == 0
        unassigned = next(item for item in result["runs"] if item["run"]["doctor_name"] == "بیمه بدون پزشک")
        assert unassigned["insurance_rows"] == 1

        # خدمت جدید واقعاً به کاتالوگ اضافه شده است
        catalog_after = client.get(f"/api/catalog?q={learned_service}").json()
        assert catalog_after["total"] == 1
        assert catalog_after["items"][0]["source"] == "auto"

        # پرونده‌ها در گزارش‌ها دیده می‌شوند
        runs = client.get("/api/runs?year=1402&month=2").json()
        assert len({run["id"] for run in runs["items"]}) == len(result["runs"])

        # پزشک جدید در مدیریت پزشکان ثبت شده است
        doctors = client.get(f"/api/doctors?q={suffix}").json()
        assert doctors["total"] == 3


def test_split_respects_auto_create_off():
    suffix = uuid.uuid4().hex[:5]
    missing_doctor = f"دکتر بدون ثبت {suffix}"
    his_rows = [
        ["نام بیمار", "تاریخ", "نام پزشک", "خدمت"],
        ["ناشناس یک", "05/03", missing_doctor, "ویزیت"],
    ]
    insurance_rows = [
        ["کد ملی", "نام بیمار", "نوع نسخه", "تاریخ نسخه"],
        ["0099999999", "بی بیمه", "ویزیت", "1402/03/06"],
    ]
    with TestClient(app) as client:
        login(client)
        preview = client.post(
            "/api/recon/preview",
            files={
                "his_file": ("h.xlsx", make_xlsx(his_rows), XLSX_MIME),
                "insurance_file": ("i.xlsx", make_xlsx(insurance_rows), XLSX_MIME),
            },
            data={
                "doctor_id": "0", "year": "1402", "month": "3", "split_doctors": "1",
                "options": '{"auto_create_doctors": false, "auto_learn_services": false}',
            },
        )
        assert preview.status_code == 200, preview.text
        data = preview.json()
        execute = client.post(
            "/api/recon/execute",
            json={
                "temp_id": data["temp_id"],
                "options": {"auto_create_doctors": False, "auto_learn_services": False},
            },
        )
        assert execute.status_code == 200, execute.text
        result = execute.json()
        assert len(result["runs"]) == 2
        loose = next(item for item in result["runs"] if suffix in item["run"]["doctor_name"])
        assert loose["run"]["doctor_id"] is None
        assert loose["his_rows"] == 1
        assert any(suffix in name for name in result["skipped_doctors"])
        assert client.get(f"/api/doctors?q={suffix}").json()["total"] == 0


def test_switching_back_to_single_doctor_after_split_preview():
    """اگر کاربر از حالت تفکیک به تک‌پزشک برگردد، همان فایل‌های موقت باید تک‌پزشک تحلیل شوند."""
    suffix = uuid.uuid4().hex[:5]
    doctor_name = f"دکتر نمونه {suffix}"
    his_rows = [
        ["نام بیمار", "تاریخ", "نام پزشک", "خدمت"],
        ["بیمار نمونه", "07/04", doctor_name, "ویزیت"],
    ]
    insurance_rows = [
        ["کد ملی", "نام بیمار", "نوع نسخه", "تاریخ نسخه"],
        ["0012345678", "بیمار نمونه", "ویزیت", "1402/04/07"],
    ]
    with TestClient(app) as client:
        login(client)
        created = client.post("/api/doctors", json={"full_name": doctor_name, "is_active": True})
        assert created.status_code == 200, created.text
        doctor_id = created.json()["doctor"]["id"]
        files = {
            "his_file": ("h2.xlsx", make_xlsx(his_rows), XLSX_MIME),
            "insurance_file": ("i2.xlsx", make_xlsx(insurance_rows), XLSX_MIME),
        }
        split = client.post(
            "/api/recon/preview", files=files,
            data={"doctor_id": "0", "year": "1402", "month": "4", "split_doctors": "1", "options": "{}"},
        )
        assert split.status_code == 200, split.text
        assert split.json()["split_doctors"] is True

        single = client.post(
            "/api/recon/preview",
            data={
                "temp_id": split.json()["temp_id"], "doctor_id": str(doctor_id),
                "year": "1402", "month": "4", "split_doctors": "0", "options": "{}",
            },
        )
        assert single.status_code == 200, single.text
        data = single.json()
        assert data["split_doctors"] is False
        assert data["doctor"]["id"] == doctor_id
