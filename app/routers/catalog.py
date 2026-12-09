"""کاتالوگ خدمات و قواعد دسته‌بندی."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..classifier import CATEGORY_LABELS, CATEGORIES, ServiceClassifier
from ..db import get_db, get_settings, load_catalog
from ..deps import audit, get_current_user, require
from ..models import CatalogItem, User
from ..normalize import key_text, normalize_text
from ..serializers import meta_payload

router = APIRouter(prefix="/api/catalog", tags=["catalog"])


class CatalogPayload(BaseModel):
    name: str = Field(min_length=1, max_length=256)
    category: str
    is_active: bool = True


class BulkPayload(BaseModel):
    items: list[CatalogPayload] = []
    overwrite: bool = False


class ClassifyPayload(BaseModel):
    text: str = ""


def _validate_category(category: str) -> str:
    if category not in CATEGORIES:
        raise HTTPException(status_code=400, detail="دسته انتخاب‌شده معتبر نیست.")
    return category


@router.get("")
def list_catalog(q: str = "", category: str = "", page: int = 1, page_size: int = 50,
                 db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    stmt = select(CatalogItem)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(CatalogItem.name.ilike(like))
    if category:
        stmt = stmt.where(CatalogItem.category == category)
    stmt = stmt.order_by(CatalogItem.category, CatalogItem.name)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    page = max(1, page)
    page_size = max(1, min(page_size, 300))
    items = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()

    counts = dict(
        db.execute(select(CatalogItem.category, func.count()).group_by(CatalogItem.category)).all()
    )
    return {
        "items": [
            {
                "id": item.id,
                "name": item.name,
                "category": item.category,
                "category_label": CATEGORY_LABELS.get(item.category, item.category),
                "source": item.source,
                "is_active": bool(item.is_active),
            }
            for item in items
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "counts": [
            {"key": key, "label": CATEGORY_LABELS[key], "count": counts.get(key, 0)} for key in CATEGORIES
        ],
    }


@router.post("")
def create_item(payload: CatalogPayload, request: Request, db: Session = Depends(get_db),
                user: User = Depends(require("catalog.manage"))):
    name = normalize_text(payload.name)
    if not name:
        raise HTTPException(status_code=400, detail="نام خدمت خالی است.")
    category = _validate_category(payload.category)
    normalized = key_text(name)
    existing = db.execute(select(CatalogItem).where(CatalogItem.normalized == normalized)).scalar_one_or_none()
    if existing:
        existing.category = category
        existing.name = name
        existing.is_active = payload.is_active
        db.commit()
        audit(db, user, "update_catalog", "catalog", existing.id, f"به‌روزرسانی خدمت {name}", request)
        db.commit()
        return {"message": "این خدمت قبلاً ثبت شده بود و دسته آن به‌روزرسانی شد.", "id": existing.id}
    item = CatalogItem(name=name, normalized=normalized, category=category, source="manual",
                       is_active=payload.is_active)
    db.add(item)
    db.commit()
    db.refresh(item)
    audit(db, user, "create_catalog", "catalog", item.id, f"افزودن خدمت {name}", request)
    db.commit()
    return {"message": "خدمت به کاتالوگ اضافه شد.", "id": item.id}


@router.put("/{item_id}")
def update_item(item_id: int, payload: CatalogPayload, request: Request, db: Session = Depends(get_db),
                user: User = Depends(require("catalog.manage"))):
    item = db.get(CatalogItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="خدمت پیدا نشد.")
    name = normalize_text(payload.name)
    normalized = key_text(name)
    if not normalized:
        raise HTTPException(status_code=400, detail="نام خدمت خالی است.")
    duplicate = db.execute(
        select(CatalogItem).where(CatalogItem.normalized == normalized, CatalogItem.id != item_id)
    ).scalar_one_or_none()
    if duplicate:
        raise HTTPException(status_code=400, detail="خدمتی با همین نام وجود دارد.")
    item.name = name
    item.normalized = normalized
    item.category = _validate_category(payload.category)
    item.is_active = payload.is_active
    db.commit()
    audit(db, user, "update_catalog", "catalog", item.id, f"ویرایش خدمت {name}", request)
    db.commit()
    return {"message": "تغییرات ذخیره شد."}


@router.delete("/{item_id}")
def delete_item(item_id: int, request: Request, db: Session = Depends(get_db),
                user: User = Depends(require("catalog.manage"))):
    item = db.get(CatalogItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="خدمت پیدا نشد.")
    name = item.name
    db.delete(item)
    db.commit()
    audit(db, user, "delete_catalog", "catalog", item_id, f"حذف خدمت {name}", request)
    db.commit()
    return {"message": "خدمت حذف شد."}


@router.post("/bulk")
def bulk_create(payload: BulkPayload, request: Request, db: Session = Depends(get_db),
                user: User = Depends(require("catalog.manage"))):
    if not payload.items:
        raise HTTPException(status_code=400, detail="فهرست خدمات خالی است.")
    existing = {
        item.normalized: item
        for item in db.execute(select(CatalogItem)).scalars()
    }
    created = updated = skipped = 0
    for entry in payload.items:
        name = normalize_text(entry.name)
        normalized = key_text(name)
        if not normalized:
            continue
        _validate_category(entry.category)
        if normalized in existing:
            item = existing[normalized]
            if payload.overwrite and item.category != entry.category:
                item.category = entry.category
                updated += 1
            else:
                skipped += 1
            continue
        item = CatalogItem(name=name, normalized=normalized, category=entry.category,
                           source="learned", is_active=True)
        db.add(item)
        existing[normalized] = item
        created += 1
    db.commit()
    audit(db, user, "bulk_catalog", "catalog", "", f"افزودن گروهی {created} خدمت", request)
    db.commit()
    return {
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "message": f"{created} خدمت افزوده شد، {updated} خدمت به‌روزرسانی شد و {skipped} مورد تکراری بود.",
    }


@router.post("/classify")
def classify_text(payload: ClassifyPayload, db: Session = Depends(get_db),
                  _user: User = Depends(get_current_user)):
    settings = get_settings(db)
    classifier = ServiceClassifier(
        load_catalog(db),
        fuzzy_threshold=float(settings.get("catalog", {}).get("fuzzy_threshold", 0.9) or 0.9),
    )
    result = classifier.classify(payload.text)
    return {
        "category": result.category,
        "label": CATEGORY_LABELS.get(result.category, result.category),
        "confidence": result.confidence,
        "reason": result.reason,
        "in_catalog": key_text(payload.text) in classifier.catalog,
    }


@router.get("/categories")
def categories():
    return {"categories": [{"key": key, "label": CATEGORY_LABELS[key]} for key in CATEGORIES],
            "meta": meta_payload()}
