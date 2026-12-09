"""ده تم رنگی مناسب بیمارستان و حسابداری بیمارستان.

هر تم شامل رنگ اصلی، رنگ مکمل، رنگ‌های ملایم پس‌زمینه و پالت نمودارهاست.
رابط کاربری با خواندن این پالت، متغیرهای CSS را می‌سازد؛ خروجی اکسل هم از
همین رنگ‌ها استفاده می‌کند.
"""
from __future__ import annotations

THEMES: list[dict] = [
    {
        "id": "teal",
        "name": "سبز درمانی",
        "description": "آرام، بالینی و مناسب محیط درمانی",
        "primary": "#0f766e",
        "primary_dark": "#115e59",
        "accent": "#14b8a6",
        "soft": "#ecfdf5",
        "border": "#99f6e4",
        "gradient": ["#0f766e", "#0d9488", "#14b8a6"],
        "charts": ["#0f766e", "#14b8a6", "#0ea5e9", "#f59e0b", "#8b5cf6", "#ef4444"],
    },
    {
        "id": "blue",
        "name": "آبی اعتماد",
        "description": "رسمی و قابل اعتماد برای گزارش‌های مالی",
        "primary": "#1d4ed8",
        "primary_dark": "#1e3a8a",
        "accent": "#3b82f6",
        "soft": "#eff6ff",
        "border": "#bfdbfe",
        "gradient": ["#1e3a8a", "#1d4ed8", "#3b82f6"],
        "charts": ["#1d4ed8", "#3b82f6", "#06b6d4", "#f59e0b", "#10b981", "#ef4444"],
    },
    {
        "id": "indigo",
        "name": "نیلی حرفه‌ای",
        "description": "مدرن و شیک با کنتراست بالا",
        "primary": "#4338ca",
        "primary_dark": "#312e81",
        "accent": "#6366f1",
        "soft": "#eef2ff",
        "border": "#c7d2fe",
        "gradient": ["#312e81", "#4338ca", "#6366f1"],
        "charts": ["#4338ca", "#6366f1", "#8b5cf6", "#06b6d4", "#f59e0b", "#10b981"],
    },
    {
        "id": "emerald",
        "name": "زمردی",
        "description": "تازه و پرانرژی، مناسب داشبوردهای مدیریتی",
        "primary": "#047857",
        "primary_dark": "#064e3b",
        "accent": "#10b981",
        "soft": "#ecfdf5",
        "border": "#a7f3d0",
        "gradient": ["#064e3b", "#047857", "#10b981"],
        "charts": ["#047857", "#10b981", "#34d399", "#0ea5e9", "#f59e0b", "#6366f1"],
    },
    {
        "id": "rose",
        "name": "یاقوتی",
        "description": "هشدارهای مالی و مغایرت‌ها را برجسته می‌کند",
        "primary": "#be123c",
        "primary_dark": "#881337",
        "accent": "#f43f5e",
        "soft": "#fff1f2",
        "border": "#fecdd3",
        "gradient": ["#881337", "#be123c", "#f43f5e"],
        "charts": ["#be123c", "#f43f5e", "#fb7185", "#f59e0b", "#0ea5e9", "#10b981"],
    },
    {
        "id": "amber",
        "name": "کهربایی",
        "description": "گرم و خوانا برای کارهای حسابداری",
        "primary": "#b45309",
        "primary_dark": "#78350f",
        "accent": "#f59e0b",
        "soft": "#fffbeb",
        "border": "#fde68a",
        "gradient": ["#78350f", "#b45309", "#f59e0b"],
        "charts": ["#b45309", "#f59e0b", "#fbbf24", "#0ea5e9", "#10b981", "#8b5cf6"],
    },
    {
        "id": "violet",
        "name": "بنفش سلطنتی",
        "description": "لوکس و متمایز برای جلسات مدیریتی",
        "primary": "#6d28d9",
        "primary_dark": "#4c1d95",
        "accent": "#8b5cf6",
        "soft": "#f5f3ff",
        "border": "#ddd6fe",
        "gradient": ["#4c1d95", "#6d28d9", "#8b5cf6"],
        "charts": ["#6d28d9", "#8b5cf6", "#a78bfa", "#ec4899", "#f59e0b", "#14b8a6"],
    },
    {
        "id": "cyan",
        "name": "فیروزه‌ای",
        "description": "روشن و شاداب با حس cleanliness",
        "primary": "#0e7490",
        "primary_dark": "#164e63",
        "accent": "#06b6d4",
        "soft": "#ecfeff",
        "border": "#a5f3fc",
        "gradient": ["#164e63", "#0e7490", "#06b6d4"],
        "charts": ["#0e7490", "#06b6d4", "#22d3ee", "#6366f1", "#f59e0b", "#10b981"],
    },
    {
        "id": "slate",
        "name": "خاکستری بالینی",
        "description": "رسمی، کم‌رنگ و مناسب پرینت",
        "primary": "#334155",
        "primary_dark": "#1e293b",
        "accent": "#64748b",
        "soft": "#f8fafc",
        "border": "#cbd5e1",
        "gradient": ["#1e293b", "#334155", "#64748b"],
        "charts": ["#334155", "#64748b", "#94a3b8", "#0ea5e9", "#10b981", "#f59e0b"],
    },
    {
        "id": "charcoal_gold",
        "name": "زغالی طلایی",
        "description": "ترکیب رسمی زغالی و طلایی برای گزارش‌های ویژه",
        "primary": "#1f2937",
        "primary_dark": "#111827",
        "accent": "#c9a227",
        "soft": "#fdf8e7",
        "border": "#eed9a0",
        "gradient": ["#111827", "#1f2937", "#c9a227"],
        "charts": ["#1f2937", "#c9a227", "#b8860b", "#0ea5e9", "#10b981", "#8b5cf6"],
    },
]

THEME_IDS = [t["id"] for t in THEMES]
DEFAULT_THEME = "teal"


def get_theme(theme_id: str | None) -> dict:
    for theme in THEMES:
        if theme["id"] == theme_id:
            return theme
    return THEMES[0]
