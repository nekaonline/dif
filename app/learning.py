"""یادگیری خودکار: خدمات ناشناخته‌ی فایل‌ها که دسته‌ی آن‌ها قابل تشخیص است به کاتالوگ اضافه می‌شوند."""
from __future__ import annotations

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from .classifier import UNKNOWN, ServiceClassifier, category_label
from .models import CatalogItem
from .normalize import key_text, normalize_text


def collect_service_candidates(
    parsed_files: list,
    classifier: ServiceClassifier,
    limit: int = 500,
) -> list[dict]:
    """خدمات موجود در فایل که هنوز در کاتالوگ نیستند و کلاسیفایر برایشان دسته‌ی مشخصی می‌دهد."""
    counts: Counter = Counter()
    categories: dict[str, str] = {}
    confidence: dict[str, float] = {}

    for parsed in parsed_files:
        if parsed is None:
            continue
        for record in parsed.records:
            name = normalize_text(record.service_text)
            if not name:
                continue
            key = key_text(name)
            if not key or key in classifier.catalog:
                continue
            result = classifier.classify(name)
            # خدمات تقریباً مشابه کاتالوگ نیازی به افزودن ندارند؛ فقط دسته‌های مستندشده
            if result.category == UNKNOWN or result.reason == "catalog_fuzzy":
                continue
            counts[name] += 1
            categories.setdefault(name, result.category)
            confidence[name] = max(confidence.get(name, 0.0), float(result.confidence or 0))

    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [
        {
            "name": name,
            "normalized": key_text(name),
            "category": categories[name],
            "category_label": category_label(categories[name]),
            "count": count,
            "confidence": round(confidence.get(name, 0.0), 2),
        }
        for name, count in ordered[:limit]
    ]


def apply_service_candidates(db: Session, candidates: list[dict]) -> list[CatalogItem]:
    """افزودن خدمات پیشنهادی به کاتالوگ با جلوگیری از تکرار (کلید نرمال‌شده یکتاست)."""
    if not candidates:
        return []
    existing = set(db.execute(select(CatalogItem.normalized)).scalars())
    added: list[CatalogItem] = []
    for item in candidates:
        key = item.get("normalized") or key_text(item.get("name", ""))
        if not key or key in existing:
            continue
        row = CatalogItem(
            name=item["name"],
            normalized=key,
            category=item["category"],
            source="auto",
            is_active=True,
        )
        db.add(row)
        existing.add(key)
        added.append(row)
    if added:
        db.flush()
    return added
