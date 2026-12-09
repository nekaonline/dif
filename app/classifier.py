"""تشخیص هوشمند دسته‌ی خدمت: ویزیت / دارو / پاراکلینیک / خدمات.

اولویت تشخیص:
۱) کاتالوگ خدمات ثبت‌شده توسط مدیر (تطبیق دقیق یا تقریبی نام خدمت)
۲) قواعد کلیدواژه‌ای وزن‌دار
۳) نامشخص (به‌همراه پیشنهاد برای افزودن به کاتالوگ)
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from functools import lru_cache

from .normalize import key_text, normalize_text

VISIT = "visit"
DRUG = "drug"
PARACLINIC = "paraclinic"
SERVICE = "service"
UNKNOWN = "unknown"

CATEGORIES = (VISIT, DRUG, PARACLINIC, SERVICE, UNKNOWN)

CATEGORY_LABELS = {
    VISIT: "ویزیت",
    DRUG: "دارو",
    PARACLINIC: "پاراکلینیک",
    SERVICE: "خدمات",
    UNKNOWN: "نامشخص",
}

CATEGORY_COLORS = {
    VISIT: "#2563eb",
    DRUG: "#16a34a",
    PARACLINIC: "#7c3aed",
    SERVICE: "#f59e0b",
    UNKNOWN: "#94a3b8",
}

# دسته‌هایی که «بسته‌ی ویزیت» بیمار در یک روز را می‌سازند (حداکثر یک مورد در روز)
ENCOUNTER_CATEGORIES = (VISIT, DRUG, PARACLINIC)


@dataclass(frozen=True)
class Classification:
    category: str
    confidence: float
    reason: str = ""

    @property
    def label(self) -> str:
        return CATEGORY_LABELS.get(self.category, self.category)


# ---------------------------------------------------------------------------
# قواعد کلیدواژه‌ای. هر واژه با وزن خودش؛ بالاترین امتیاز برنده است.
# ---------------------------------------------------------------------------
_KEYWORDS: dict[str, list[tuple[str, int]]] = {
    VISIT: [
        ("حق ویزیت", 120), ("ویزیت", 110), ("ویزيت", 110), ("ویزیت پزشک", 120),
        ("معاینه", 80), ("مشاوره پزشکی", 70), ("مشاوره", 45), ("ویزیت اولیه", 120),
        ("ویزیت مجدد", 120), ("ویزیت اورژانس", 120), ("ویزیت تخصصی", 120),
        ("visit", 100), ("consultation", 70), ("consult", 60), ("examination", 60),
        ("کد ویزیت", 100), ("حق visite", 100),
    ],
    DRUG: [
        ("دارو", 80), ("نسخه دارو", 100), ("دارویی", 90), ("قرص", 90), ("کپسول", 90),
        ("شربت", 80), ("آمپول", 80), ("ویال", 70), ("سوسپانسیون", 80), ("قطره", 65),
        ("پماد", 70), ("کرم موضعی", 65), ("اسپری", 55), ("محلول", 45), ("ژل", 45),
        ("drop", 50), ("tablet", 70), ("capsule", 70), ("syrup", 60), ("injection", 40),
        ("مکمل", 45), ("ویتامین", 40), ("مسکن", 55), ("آنتی‌بیوتیک", 80),
        ("آنتی بیوتیک", 80), ("داروخانه", 60), ("تزریق دارو", 80),
    ],
    PARACLINIC: [
        ("پاراکلینیک", 130), ("آزمایش", 90), ("آزمايش", 90), ("رادیوگرافی", 100),
        ("رادیولوژی", 100), ("سونوگرافی", 100), ("سی تی اسکن", 100), ("سی‌تی اسکن", 100),
        ("سی‌تی‌اسکن", 100), ("ct scan", 100), ("ام آر آی", 100), ("ام‌آر‌آی", 100),
        ("ام آر ای", 100), ("mri", 90), ("اکو", 70), ("اکوکاردیوگرافی", 100),
        ("نوار قلب", 100), ("ecg", 90), ("ekg", 90), ("پاتولوژی", 100),
        ("ماموگرافی", 100), ("اسپیرومتری", 90), ("آندوسکوپی", 90),
        ("کولونوسکوپی", 90), ("تست ورزش", 85), ("تست ورزشی", 85), ("تراکم استخوان", 95),
        ("سنجش تراکم", 90), ("شنوایی‌سنجی", 85), ("بینایی‌سنجی", 85), ("ادیومتری", 80),
        ("تصویربرداری", 90), ("سونوگراف", 85), ("lab", 60), ("laboratory", 70),
        ("radiology", 90), ("ultrasound", 80), ("sonography", 80), ("pathology", 85),
        ("holter", 80), ("هولتر", 85), ("آسم و آلرژی", 40), ("نوار عصبی", 85),
        ("emg", 80), ("ncv", 80), ("آزمایشگاه", 60),
    ],
    SERVICE: [
        ("خدمات پزشکی", 130), ("خدمات درمانی", 130), ("خدمت پزشکی", 120),
        ("خدمات", 80), ("خدمت", 60), ("تزریقات", 100), ("پانسمان", 90),
        ("بخیه", 80), ("کشیدن بخیه", 90), ("گچ‌گیری", 90), ("گچ گیری", 90),
        ("سرم درمانی", 90), ("سرم تراپی", 90), ("واکسیناسیون", 90), ("واکسن", 70),
        ("حجامت", 85), ("فصد", 80), ("زالو درمانی", 85), ("نواربندی", 80),
        ("کنترل فشار خون", 60), ("اکسیژن درمانی", 85), ("نبولایزر", 75),
        ("شستشوی زخم", 85), ("درآوردن ناخن", 85), ("کورتاژ", 85), ("خون‌گیری", 80),
        ("blood draw", 70), ("dressing", 80), ("injection service", 70),
    ],
}

_CATEGORY_PRIORITY = {VISIT: 3, DRUG: 2, PARACLINIC: 4, SERVICE: 1}


@lru_cache(maxsize=200_000)
def _similarity(left: str, right: str) -> float:
    """نسبت شباهت دو رشته با کش؛ در فایل‌های بزرگ هزاران مقایسه تکراری رخ می‌دهد."""
    return difflib.SequenceMatcher(None, left, right).ratio()


def _keyword_scores(text: str) -> dict[str, int]:
    scores: dict[str, int] = {}
    for category, patterns in _KEYWORDS.items():
        total = 0
        for pattern, weight in patterns:
            if pattern in text:
                total = max(total, weight)
        if total:
            scores[category] = total
    return scores


class ServiceClassifier:
    """کلاسیفایر با کاتالوگ قابل به‌روزرسانی در حافظه."""

    def __init__(self, catalog: dict[str, str] | None = None, fuzzy_threshold: float = 0.9):
        # کلید: نام نرمال‌شده‌ی خدمت (بدون فاصله) → دسته
        self.catalog: dict[str, str] = {}
        self.fuzzy_threshold = fuzzy_threshold
        self.catalog_keys: list[str] = []
        self._cache: dict[str, Classification] = {}
        if catalog:
            for name, category in catalog.items():
                self.add(name, category)

    def add(self, name: str, category: str) -> None:
        key = key_text(name)
        if not key or category not in CATEGORIES:
            return
        self.catalog[key] = category
        if key not in self.catalog_keys:
            self.catalog_keys.append(key)
        self._cache.clear()

    def classify(self, value) -> Classification:
        text = normalize_text(value)
        if not text:
            return Classification(UNKNOWN, 0.0, "empty")
        cached = self._cache.get(text)
        if cached is not None:
            return cached

        key = text.replace(" ", "").lower()
        if len(key) < 2 or key.isdigit():
            result = Classification(UNKNOWN, 0.0, "numeric")
            self._cache[text] = result
            return result

        category = self.catalog.get(key)
        if category:
            result = Classification(category, 1.0, "catalog")
            self._cache[text] = result
            return result

        # تطبیق تقریبی با کاتالوگ (تحمل غلط تایپی و اختلاف جزئی)
        if self.catalog_keys and len(key) >= 4:
            best_key = None
            best_ratio = 0.0
            for candidate in self.catalog_keys:
                if abs(len(candidate) - len(key)) > 6:
                    continue
                ratio = _similarity(key, candidate)
                if ratio > best_ratio:
                    best_ratio, best_key = ratio, candidate
            if best_key and best_ratio >= self.fuzzy_threshold:
                result = Classification(self.catalog[best_key], round(best_ratio, 2), "catalog_fuzzy")
                self._cache[text] = result
                return result

        scores = _keyword_scores(text)
        if not scores:
            result = Classification(UNKNOWN, 0.0, "no_rule")
            self._cache[text] = result
            return result
        ranked = sorted(
            scores.items(),
            key=lambda kv: (kv[1], _CATEGORY_PRIORITY.get(kv[0], 0)),
            reverse=True,
        )
        category, score = ranked[0]
        # اطمینان: نسبت به ۱۳۰ (سقف وزن‌ها)
        confidence = min(0.95, max(0.35, score / 130))
        result = Classification(category, round(confidence, 2), "keyword")
        self._cache[text] = result
        return result

    def suggest_catalog_entries(self, values: list[str], category: str, limit: int = 500) -> list[str]:
        """مقادیری که هنوز در کاتالوگ نیستند ولی دسته‌ی مشخصی دارند."""
        out = []
        seen = set()
        for value in values:
            text = normalize_text(value)
            key = text.replace(" ", "").lower()
            if not text or key in seen or key in self.catalog:
                continue
            seen.add(key)
            if self.classify(value).category == category:
                out.append(text)
            if len(out) >= limit:
                break
        return out


def classify(value, catalog: dict[str, str] | None = None) -> Classification:
    return ServiceClassifier(catalog).classify(value)


def category_label(category: str) -> str:
    return CATEGORY_LABELS.get(category, category)


def normalize_category(value: str) -> str:
    """تبدیل ورودی کاربر (فارسی/انگلیسی) به کد دسته."""
    text = key_text(value)
    lookup = {
        "ویزیت": VISIT, "ویزيت": VISIT, "visit": VISIT,
        "دارو": DRUG, "drug": DRUG,
        "پاراکلینیک": PARACLINIC, "paraclinic": PARACLINIC, "پاراکلینکی": PARACLINIC,
        "خدمات": SERVICE, "خدمت": SERVICE, "service": SERVICE,
        "نامشخص": UNKNOWN, "unknown": UNKNOWN,
    }
    return lookup.get(text, UNKNOWN)
