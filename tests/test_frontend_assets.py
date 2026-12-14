"""تست‌های محافظتی برای دو باگ چیدمان و قالب‌بندی سال در رابط کاربری."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_sidebar_backdrop_is_hidden_on_desktop():
    """پس‌زمینه منوی موبایل نباید در دسکتاپ یک آیتم گرید شود (باگ به‌هم‌ریختن چیدمان)."""
    css = (ROOT / "static/css/app.css").read_text(encoding="utf-8")
    base_rules = css.split("@media")[0]
    assert ".sidebar-backdrop { display: none; }" in base_rules
    assert "grid-template-columns: var(--sidebar-w) 1fr" in base_rules


def test_years_have_no_thousand_separator():
    ui = (ROOT / "static/js/ui.js").read_text(encoding="utf-8")
    assert "useGrouping: false" in ui
    assert "export function faYear" in ui

    for view in ("dashboard", "recon-new", "reports", "runs"):
        text = (ROOT / "static/js/views" / f"{view}.js").read_text(encoding="utf-8")
        assert "faYear" in text, f"{view} از faYear استفاده نمی‌کند"
        assert "${fa(year)}" not in text, f"{view} سال را با جداکننده هزارگان نشان می‌دهد"
