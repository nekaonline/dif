"""اتصال پایگاه داده، تنظیمات پیش‌فرض و داده‌های اولیه."""
from __future__ import annotations

import copy
import json
from datetime import datetime
from typing import Iterator

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from .config import DB_PATH, ensure_dirs
from .models import Base, CatalogItem, Doctor, Setting, User
from .normalize import key_text
from .security import DEFAULT_ROLE_PERMISSIONS, hash_password

ensure_dirs()

engine = create_engine(
    f"sqlite:///{DB_PATH}",
    connect_args={"check_same_thread": False, "timeout": 30},
    future=True,
)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_connection, _connection_record):  # noqa: ANN001
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_db() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


DEFAULT_SETTINGS: dict = {
    "general": {
        "hospital_name": "بیمارستان امام رضا (ع)",
        "hospital_address": "",
        "organization": "واحد حسابداری بیمارستان",
        "theme": "teal",
        "font_scale": "normal",
        "show_tips": True,
        "footer_note": "این گزارش به‌صورت خودکار توسط سامانه مغایرت‌گیری ویزیت پزشکان تهیه شده است.",
    },
    "comparison": {
        "exclude_services": True,
        "category_match_mode": "lenient",
        "count_duplicates_as_mismatch": False,
        "max_per_category_per_day": 1,
        "match_mode": "code",
        "filter_period": True,
        "include_other_doctors": False,
        "date_order": "auto",
        "auto_learn_services": True,
        "auto_create_doctors": True,
    },
    "backup": {
        "auto_enabled": True,
        "interval_hours": 24,
        "keep_count": 20,
        "last_run": None,
    },
    "security": {
        "session_hours": 12,
        "max_login_attempts": 5,
        "lock_minutes": 10,
        "password_min_length": 6,
    },
    "reports": {
        "default_year": None,
        "items_per_page": 25,
    },
    "catalog": {
        "fuzzy_threshold": 0.9,
        "auto_learn": True,
    },
}

CATALOG_SEED: list[tuple[str, str]] = [
    ("ویزیت", "visit"),
    ("حق ویزیت", "visit"),
    ("ویزیت پزشک عمومی", "visit"),
    ("ویزیت پزشک متخصص", "visit"),
    ("ویزیت اورژانس", "visit"),
    ("ویزیت مجدد", "visit"),
    ("مشاوره پزشکی", "visit"),
    ("دارو", "drug"),
    ("نسخه دارویی", "drug"),
    ("تحویل دارو", "drug"),
    ("آزمایش خون", "paraclinic"),
    ("آزمایش ادرار", "paraclinic"),
    ("آزمایشگاه", "paraclinic"),
    ("رادیوگرافی", "paraclinic"),
    ("سونوگرافی", "paraclinic"),
    ("سی‌تی اسکن", "paraclinic"),
    ("ام‌آر‌آی", "paraclinic"),
    ("نوار قلب", "paraclinic"),
    ("اکوکاردیوگرافی", "paraclinic"),
    ("پاتولوژی", "paraclinic"),
    ("ماموگرافی", "paraclinic"),
    ("اسپیرومتری", "paraclinic"),
    ("آندوسکوپی", "paraclinic"),
    ("تزریقات", "service"),
    ("پانسمان", "service"),
    ("بخیه", "service"),
    ("کشیدن بخیه", "service"),
    ("سرم درمانی", "service"),
    ("واکسیناسیون", "service"),
    ("کنترل فشار خون", "service"),
    ("اکسیژن درمانی", "service"),
    ("گچ‌گیری", "service"),
]

DEMO_DOCTORS = [
    ("دکتر علیرضا محمدی", "متخصص داخلی", "داخلی"),
    ("دکتر مریم حسینی", "متخصص اطفال", "اطفال"),
    ("دکتر سعید کریمی", "متخصص قلب و عروق", "قلب"),
    ("دکتر زهرا رضایی", "متخصص زنان و زایمان", "زنان"),
    ("دکتر محمد امینی", "پزشک عمومی", "اورژانس"),
    ("دکتر فاطمه نوری", "متخصص گوش، حلق و بینی", "ENT"),
]


MIGRATION_COLUMNS = {
    "run_records": {
        "tariff_amount": "REAL DEFAULT 0",
        "patient_share": "REAL DEFAULT 0",
        "organization_share": "REAL DEFAULT 0",
        "tracking_code": "VARCHAR(64) DEFAULT ''",
    },
    "discrepancies": {
        "tariff_amount": "REAL DEFAULT 0",
        "patient_share": "REAL DEFAULT 0",
        "organization_share": "REAL DEFAULT 0",
        "tracking_code": "VARCHAR(64) DEFAULT ''",
        "insurance_tracking_code": "VARCHAR(64) DEFAULT ''",
    },
}


def migrate_schema() -> None:
    """افزودن ستون‌های جدید به دیتابیس‌های موجود بدون نیاز به ابزار مهاجرت."""
    with engine.begin() as connection:
        for table, columns in MIGRATION_COLUMNS.items():
            existing = {row[1] for row in connection.exec_driver_sql(f"PRAGMA table_info({table})")}
            for name, ddl in columns.items():
                if name not in existing:
                    connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def init_db(seed_demo: bool = True) -> None:
    Base.metadata.create_all(engine)
    migrate_schema()
    with SessionLocal() as session:
        _seed_settings(session)
        _seed_admin(session)
        _seed_catalog(session)
        _seed_doctors(session)
        session.commit()

    if seed_demo:
        try:
            from .demo import seed_demo_run

            seed_demo_run()
        except Exception as exc:  # noqa: BLE001
            print(f"[demo] ایجاد داده نمونه انجام نشد: {exc}")


def _seed_settings(session: Session) -> None:
    existing = {row.key for row in session.execute(select(Setting)).scalars()}
    for key, value in DEFAULT_SETTINGS.items():
        if key not in existing:
            session.add(Setting(key=key, value=json.dumps(value, ensure_ascii=False)))


def _seed_admin(session: Session) -> None:
    if session.execute(select(User).limit(1)).scalar_one_or_none():
        return
    admin = User(
        username="admin",
        full_name="مدیر سیستم",
        password_hash=hash_password("admin123"),
        role="admin",
        is_active=True,
        must_change_password=True,
        note="کاربر پیش‌فرض؛ پس از اولین ورود رمز را تغییر دهید.",
    )
    admin.set_permissions(DEFAULT_ROLE_PERMISSIONS["admin"])
    session.add(admin)


def _seed_catalog(session: Session) -> None:
    if session.execute(select(CatalogItem).limit(1)).scalar_one_or_none():
        return
    for name, category in CATALOG_SEED:
        session.add(
            CatalogItem(
                name=name,
                normalized=key_text(name),
                category=category,
                source="seed",
                is_active=True,
            )
        )


def _seed_doctors(session: Session) -> None:
    if session.execute(select(Doctor).limit(1)).scalar_one_or_none():
        return
    for name, specialty, department in DEMO_DOCTORS:
        session.add(
            Doctor(
                full_name=name,
                specialty=specialty,
                department=department,
                is_active=True,
                is_demo=True,
                notes="پزشک نمونه؛ قابل ویرایش یا حذف",
            )
        )


# --------------------------------------------------------------------------- #
# تنظیمات
# --------------------------------------------------------------------------- #
def _deep_merge(base: dict, patch: dict) -> dict:
    result = copy.deepcopy(base)
    for key, value in (patch or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def get_settings(session: Session) -> dict:
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    for row in session.execute(select(Setting)).scalars():
        try:
            value = json.loads(row.value)
        except (json.JSONDecodeError, TypeError):
            value = row.value
        if isinstance(value, dict) and isinstance(settings.get(row.key), dict):
            settings[row.key] = _deep_merge(settings[row.key], value)
        else:
            settings[row.key] = value
    return settings


def update_settings(session: Session, patch: dict) -> dict:
    current = get_settings(session)
    merged = _deep_merge(current, patch)
    for key, value in merged.items():
        if key not in DEFAULT_SETTINGS and key not in patch:
            continue
        row = session.get(Setting, key)
        payload = json.dumps(value, ensure_ascii=False)
        if row:
            row.value = payload
            row.updated_at = datetime.now()
        else:
            session.add(Setting(key=key, value=payload))
    session.commit()
    return merged


def load_catalog(session: Session) -> dict[str, str]:
    catalog: dict[str, str] = {}
    for item in session.execute(select(CatalogItem).where(CatalogItem.is_active.is_(True))).scalars():
        catalog[item.normalized] = item.category
    return catalog
