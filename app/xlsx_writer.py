"""ساخت خروجی‌های اکسل با ظاهر حرفه‌ای و راست‌به‌چپ."""
from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from .themes import get_theme

FONT_NAME = "Tahoma"
HEADER_FILL_DEFAULT = "0F766E"

THIN = Side(style="thin", color="D5DBE3")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

RECON_COLUMNS = {
    "his_only": [
        ("patient_name", "نام و نام خانوادگی بیمار", 28),
        ("national_code", "کد ملی", 14),
        ("jalali_date", "تاریخ", 12),
        ("weekday", "روز هفته", 12),
        ("category_label", "دسته خدمت", 14),
        ("his_service", "خدمت در HIS", 34),
        ("doctor_name", "پزشک", 26),
        ("tariff_amount", "مبلغ تعرفه", 16),
        ("patient_share", "سهم بیمار", 16),
        ("organization_share", "سهم سازمان", 18),
        ("insurance_tracking_code", "کد رهگیری بیمه", 18),
        ("detail", "توضیح", 40),
    ],
    "insurance_only": [
        ("patient_name", "نام و نام خانوادگی بیمار", 28),
        ("national_code", "کد ملی", 14),
        ("jalali_date", "تاریخ", 12),
        ("weekday", "روز هفته", 12),
        ("category_label", "دسته خدمت", 14),
        ("insurance_type", "نوع نسخه در بیمه", 30),
        ("doctor_name", "پزشک", 26),
        ("tariff_amount", "مبلغ تعرفه", 16),
        ("patient_share", "سهم بیمار", 16),
        ("organization_share", "سهم سازمان", 18),
        ("insurance_tracking_code", "کد رهگیری بیمه", 18),
        ("detail", "توضیح", 40),
    ],
    "matched": [
        ("patient_name", "نام و نام خانوادگی بیمار", 28),
        ("national_code", "کد ملی", 14),
        ("jalali_date", "تاریخ", 12),
        ("weekday", "روز هفته", 12),
        ("category_label", "دسته خدمت", 14),
        ("his_service", "خدمت در HIS", 32),
        ("insurance_type", "نوع نسخه در بیمه", 30),
        ("doctor_name", "پزشک", 26),
        ("tariff_amount", "مبلغ تعرفه", 16),
        ("patient_share", "سهم بیمار", 16),
        ("organization_share", "سهم سازمان", 18),
        ("tracking_code", "کد رهگیری", 16),
        ("insurance_tracking_code", "کد رهگیری بیمه", 18),
        ("detail", "توضیح", 34),
    ],
    "duplicate": [
        ("patient_name", "نام و نام خانوادگی بیمار", 28),
        ("national_code", "کد ملی", 14),
        ("jalali_date", "تاریخ", 12),
        ("weekday", "روز هفته", 12),
        ("side", "منبع", 12),
        ("category_label", "دسته خدمت", 14),
        ("his_service", "خدمت / نوع نسخه", 32),
        ("duplicate_count", "تعداد در روز", 12),
        ("doctor_name", "پزشک", 26),
        ("tariff_amount", "مبلغ تعرفه", 16),
        ("patient_share", "سهم بیمار", 16),
        ("organization_share", "سهم سازمان", 18),
        ("tracking_code", "کد رهگیری", 16),
        ("detail", "توضیح", 42),
    ],
    "service_only": [
        ("patient_name", "نام و نام خانوادگی بیمار", 28),
        ("national_code", "کد ملی", 14),
        ("jalali_date", "تاریخ", 12),
        ("weekday", "روز هفته", 12),
        ("category_label", "دسته خدمت", 14),
        ("his_service", "خدمت در HIS", 34),
        ("doctor_name", "پزشک", 26),
        ("tariff_amount", "مبلغ تعرفه", 16),
        ("patient_share", "سهم بیمار", 16),
        ("organization_share", "سهم سازمان", 18),
        ("detail", "توضیح", 40),
    ],
    "financial": [
        ("case_label", "نوع مغایرت", 26),
        ("patient_name", "نام و نام خانوادگی بیمار", 28),
        ("national_code", "کد ملی", 14),
        ("jalali_date", "تاریخ", 12),
        ("doctor_name", "پزشک", 26),
        ("category_label", "دسته خدمت", 14),
        ("service_text", "خدمت", 32),
        ("tariff_amount", "مبلغ تعرفه", 16),
        ("patient_share", "سهم بیمار", 16),
        ("organization_share", "سهم سازمان", 18),
        ("tracking_code", "کد رهگیری", 16),
        ("insurance_tracking_code", "کد رهگیری بیمه", 18),
        ("detail", "توضیح", 38),
    ],
}

MONEY_KEYS = ("tariff_amount", "patient_share", "organization_share")

SHEET_TITLES = {
    "his_only": "ویزیت‌های موجود در HIS و غایب در بیمه",
    "insurance_only": "ویزیت‌های موجود در بیمه و غایب در HIS",
    "matched": "ویزیت‌های مطابق (پس از حذف تکراری)",
    "duplicate": "ویزیت‌های تکراری",
    "service_only": "خدمات پزشکی HIS (جدا از ویزیت/دارو/پاراکلینیک)",
    "financial": "حسابرسی مالی مغایرت‌ها",
}

SHEET_SHORT = {
    "his_only": "HIS بدون بیمه",
    "insurance_only": "بیمه بدون HIS",
    "matched": "مطابق",
    "duplicate": "تکراری",
    "service_only": "خدمات HIS",
    "financial": "حسابرسی مالی",
}

CASE_LABELS = {
    "his_only": "HIS بدون بیمه (در معرض زیان)",
    "insurance_only": "بیمه بدون HIS",
    "duplicate": "ردیف تکراری HIS",
    "service_only": "خدمت بدون پوشش بیمه",
}


def _safe(value):
    """جلوگیری از تزریق فرمول در اکسل و یکسان‌سازی مقدار."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    text = str(value)
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _title_block(ws: Worksheet, title: str, subtitle_lines: list[str], columns: int, color: str) -> int:
    """نوشتن عنوان و زیرعنوان؛ خروجی: شماره ردیف بعدی (1-based) برای هدر جدول."""
    ws.sheet_view.rightToLeft = True
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(1, columns))
    title_cell = ws.cell(row=1, column=1, value=_safe(title))
    title_cell.font = Font(name=FONT_NAME, size=15, bold=True, color="FFFFFF")
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    title_cell.fill = PatternFill("solid", fgColor=color)
    ws.row_dimensions[1].height = 30

    row = 2
    for line in subtitle_lines:
        if not line:
            continue
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max(1, columns))
        cell = ws.cell(row=row, column=1, value=_safe(line))
        cell.font = Font(name=FONT_NAME, size=9.5, color="475569")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[row].height = 18
        row += 1
    return row


def _write_table(
    ws: Worksheet,
    columns: list[tuple[str, str, int]],
    rows: list[dict],
    *,
    start_row: int,
    color: str,
    number_columns: tuple[str, ...] = (),
    empty_message: str = "موردی یافت نشد.",
    money_columns: tuple[str, ...] = (),
) -> int:
    header_row = start_row
    header_fill = PatternFill("solid", fgColor=color)
    for idx, (_, label, width) in enumerate(columns, start=1):
        cell = ws.cell(row=header_row, column=idx, value=label)
        cell.font = Font(name=FONT_NAME, size=10, bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
        ws.column_dimensions[get_column_letter(idx)].width = max(10, min(width, 50))
    ws.row_dimensions[header_row].height = 28

    if not rows:
        ws.merge_cells(start_row=header_row + 1, start_column=1, end_row=header_row + 1, end_column=len(columns))
        cell = ws.cell(row=header_row + 1, column=1, value=empty_message)
        cell.font = Font(name=FONT_NAME, size=10, italic=True, color="64748B")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        return header_row + 2

    stripe = PatternFill("solid", fgColor="F1F5F9")
    for i, data in enumerate(rows):
        r = header_row + 1 + i
        for c, (key, _, _) in enumerate(columns, start=1):
            value = _safe(data.get(key, ""))
            cell = ws.cell(row=r, column=c, value=value)
            cell.font = Font(name=FONT_NAME, size=10, color="1E293B")
            cell.border = BORDER
            cell.alignment = Alignment(
                horizontal="center" if key in number_columns else "right",
                vertical="center",
                wrap_text=False,
            )
            if isinstance(value, str) and key in ("national_code", "tracking_code", "insurance_tracking_code"):
                cell.number_format = "@"
            if (key in MONEY_KEYS or key in money_columns) and isinstance(value, (int, float)):
                cell.number_format = "#,##0"
            if i % 2 == 1:
                cell.fill = stripe
    last_row = header_row + len(rows)
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(columns))}{last_row}"
    return last_row + 1


def _page_setup(ws: Worksheet) -> None:
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True


def _summary_sheet(ws: Worksheet, meta: dict, result: dict, color: str, accent: str) -> None:
    ws.sheet_view.rightToLeft = True
    theme = meta.get("theme") or {}
    columns = 4
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=columns)
    cell = ws.cell(row=1, column=1, value=_safe(meta.get("hospital_name") or "گزارش مغایرت ویزیت"))
    cell.font = Font(name=FONT_NAME, size=16, bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor=color)
    cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 34

    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=columns)
    sub = ws.cell(row=2, column=1, value=_safe("گزارش مغایرت ویزیت پزشک — HIS در برابر سامانه بیمه"))
    sub.font = Font(name=FONT_NAME, size=11, color="475569")
    sub.alignment = Alignment(horizontal="center")
    ws.row_dimensions[2].height = 22

    info = [
        ("پزشک", meta.get("doctor_name", "—")),
        ("دوره", meta.get("period_label", "—")),
        ("تاریخ تهیه گزارش", meta.get("generated_at", "—")),
        ("تهیه‌کننده", meta.get("created_by", "—")),
        ("فایل HIS", meta.get("his_filename", "—")),
        ("فایل بیمه", meta.get("insurance_filename", "—")),
        ("شناسه پرونده", f"#{meta.get('run_id', '—')}"),
        ("شیوه تطبیق", meta.get("match_mode_label", "—")),
    ]
    r = 4
    for idx, (label, value) in enumerate(info):
        col = 1 if idx % 2 == 0 else 3
        label_cell = ws.cell(row=r, column=col, value=label)
        label_cell.font = Font(name=FONT_NAME, size=10, bold=True, color=color)
        label_cell.alignment = Alignment(horizontal="right")
        value_cell = ws.cell(row=r, column=col + 1, value=_safe(value))
        value_cell.font = Font(name=FONT_NAME, size=10, color="1E293B")
        value_cell.alignment = Alignment(horizontal="right")
        if idx % 2 == 1:
            r += 1

    stats = result.get("stats", {})
    stat_rows = [
        ("ردیف‌های فایل HIS", stats.get("his_rows", 0)),
        ("ردیف‌های فایل بیمه", stats.get("insurance_rows", 0)),
        ("مغایرت «در HIS هست و در بیمه نیست»", stats.get("his_only", 0)),
        ("مغایرت «در بیمه هست و در HIS نیست»", stats.get("insurance_only", 0)),
        ("ویزیت‌های مطابق (پس از حذف تکراری)", stats.get("matched", 0)),
        ("موارد تکراری", stats.get("duplicate", 0)),
        ("خدمات پزشکی HIS (جدا از ویزیت)", stats.get("service_only", 0)),
        ("نرخ تطابق", f"{stats.get('match_rate', 0)}%"),
    ]
    r = 10
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=columns)
    head = ws.cell(row=r, column=1, value="خلاصه آماری")
    head.font = Font(name=FONT_NAME, size=11, bold=True, color="FFFFFF")
    head.fill = PatternFill("solid", fgColor=accent)
    head.alignment = Alignment(horizontal="center")
    r += 1
    for label, value in stat_rows:
        lc = ws.cell(row=r, column=1, value=label)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
        lc.font = Font(name=FONT_NAME, size=10, color="1E293B")
        lc.alignment = Alignment(horizontal="right")
        vc = ws.cell(row=r, column=4, value=_safe(value))
        vc.font = Font(name=FONT_NAME, size=10, bold=True, color=color)
        vc.alignment = Alignment(horizontal="center")
        for c in range(1, 5):
            ws.cell(row=r, column=c).border = BORDER
        r += 1

    financial = stats.get("financial") or {}
    if financial.get("his_organization_share_total") or financial.get("lost_organization_share"):
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=columns)
        head = ws.cell(row=r, column=1, value="خلاصه مالی (ریال)")
        head.font = Font(name=FONT_NAME, size=11, bold=True, color="FFFFFF")
        head.fill = PatternFill("solid", fgColor=accent)
        head.alignment = Alignment(horizontal="center")
        r += 1
        money_rows = [
            ("مجموع تعرفه HIS", financial.get("his_tariff_total", 0)),
            ("مجموع سهم بیمار", financial.get("his_patient_share_total", 0)),
            ("مجموع سهم سازمان در HIS", financial.get("his_organization_share_total", 0)),
            ("سهم سازمان مغایرت‌های مطابق (بازیافت‌شده)", financial.get("matched_organization_share", 0)),
            ("سهم سازمان HIS بدون بیمه", financial.get("his_only_organization_share", 0)),
            ("سهم سازمان ردیف‌های تکراری HIS", financial.get("duplicate_organization_share", 0)),
            ("سهم سازمان خدمات بدون پوشش", financial.get("service_organization_share", 0)),
            ("مبلغ در معرض زیان (جمع)", financial.get("lost_organization_share", 0)),
            ("نرخ بازیافت سهم سازمان", f"{financial.get('recovery_rate', 0)}%"),
            ("بیمه بدون کد رهگیری", financial.get("insurance_tracking_missing", 0)),
        ]
        for label, value in money_rows:
            lc = ws.cell(row=r, column=1, value=label)
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
            lc.font = Font(name=FONT_NAME, size=10, color="1E293B")
            lc.alignment = Alignment(horizontal="right")
            vc = ws.cell(row=r, column=4, value=_safe(value))
            vc.font = Font(name=FONT_NAME, size=10, bold=True, color=color)
            vc.alignment = Alignment(horizontal="center")
            if isinstance(value, (int, float)):
                vc.number_format = "#,##0"
            for c in range(1, 5):
                ws.cell(row=r, column=c).border = BORDER
            r += 1

    categories = stats.get("categories") or []
    if categories:
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=columns)
        head = ws.cell(row=r, column=1, value="تفکیک بر اساس دسته خدمت")
        head.font = Font(name=FONT_NAME, size=11, bold=True, color="FFFFFF")
        head.fill = PatternFill("solid", fgColor=accent)
        head.alignment = Alignment(horizontal="center")
        r += 1
        headers = ["دسته خدمت", "تعداد در HIS", "تعداد در بیمه", "مغایرت (HIS + بیمه)"]
        for idx, label in enumerate(headers, start=1):
            cell = ws.cell(row=r, column=idx, value=label)
            cell.font = Font(name=FONT_NAME, size=10, bold=True, color=color)
            cell.alignment = Alignment(horizontal="center")
            cell.fill = PatternFill("solid", fgColor=theme.get("border", "CCFBF1"))
            cell.border = BORDER
        r += 1
        for row in categories:
            values = [
                row.get("label", ""),
                row.get("his", 0),
                row.get("insurance", 0),
                (row.get("his_only", 0) + row.get("insurance_only", 0)),
            ]
            for idx, value in enumerate(values, start=1):
                cell = ws.cell(row=r, column=idx, value=_safe(value))
                cell.font = Font(name=FONT_NAME, size=10)
                cell.alignment = Alignment(horizontal="center")
                cell.border = BORDER
            r += 1

    warnings = meta.get("warnings") or []
    if warnings:
        r += 1
        ws.cell(row=r, column=1, value="هشدارها و توضیحات").font = Font(
            name=FONT_NAME, size=11, bold=True, color="B45309"
        )
        r += 1
        for warning in warnings:
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=columns)
            cell = ws.cell(row=r, column=1, value=_safe("• " + str(warning)))
            cell.font = Font(name=FONT_NAME, size=9, color="92400E")
            cell.alignment = Alignment(horizontal="right", wrap_text=True)
            r += 1

    footer = meta.get("footer_note")
    if footer:
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=columns)
        cell = ws.cell(row=r, column=1, value=_safe(footer))
        cell.font = Font(name=FONT_NAME, size=8.5, italic=True, color="94A3B8")
        cell.alignment = Alignment(horizontal="center")

    for idx, width in enumerate((34, 26, 26, 22), start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    _page_setup(ws)


EXPORT_PARTS = ("his_only", "insurance_only", "matched", "duplicate", "service_only", "financial")

PART_LABELS = {
    "his_only": "HIS بدون بیمه",
    "insurance_only": "بیمه بدون HIS",
    "matched": "ویزیت‌های مطابق",
    "duplicate": "ویزیت‌های تکراری",
    "service_only": "خدمات HIS",
    "financial": "حسابرسی مالی",
}


def build_financial_rows(rows_by_type: dict[str, list[dict]]) -> list[dict]:
    """ترکیب همه مغایرت‌های مالی در یک فهرست واحد برای حسابرسی."""
    combined: list[dict] = []
    for row_type in ("his_only", "duplicate", "service_only", "insurance_only"):
        for original in rows_by_type.get(row_type, []):
            row = dict(original)
            if row_type == "duplicate" and row.get("side") != "HIS":
                continue
            row["case_label"] = CASE_LABELS.get(row_type, row_type)
            row["service_text"] = row.get("his_service") or row.get("insurance_type") or ""
            combined.append(row)
    combined.sort(
        key=lambda r: (r.get("jalali_date", ""), -(r.get("organization_share") or 0), r.get("patient_name", ""))
    )
    return combined


def write_part_workbook(path: str | Path, meta: dict, part: str, rows: list[dict]) -> Path:
    """ساخت فایل اکسل تک‌شیتی برای یکی از چهار خروجی اصلی (یا خدمات)."""
    if part not in EXPORT_PARTS:
        raise ValueError(f"نوع خروجی نامعتبر است: {part}")
    theme = get_theme(meta.get("theme_id"))
    color = theme["primary"].lstrip("#").upper()
    accent = theme["accent"].lstrip("#").upper()

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = SHEET_SHORT[part]
    columns = RECON_COLUMNS[part]
    next_row = _title_block(
        sheet,
        SHEET_TITLES[part],
        [
            f"{meta.get('hospital_name', '')} | پزشک: {meta.get('doctor_name', '—')} | دوره: {meta.get('period_label', '—')}",
            f"تعداد ردیف: {len(rows)} | تاریخ تهیه: {meta.get('generated_at', '')}",
        ],
        len(columns),
        color,
    )
    _write_table(
        sheet,
        columns,
        rows,
        start_row=next_row + 1,
        color=color,
        number_columns=("national_code", "duplicate_count", "jalali_date") + MONEY_KEYS,
        empty_message="برای این بخش موردی ثبت نشده است؛ یعنی مغایرتی در این دسته وجود ندارد.",
    )
    _page_setup(sheet)
    sheet.oddFooter.center.text = "تهیه‌شده توسط سامانه مغایرت‌گیری ویزیت پزشکان"
    sheet.oddFooter.center.color = accent
    workbook.save(path)
    return Path(path)


def write_recon_workbook(path: str | Path, meta: dict, result: dict) -> Path:
    """ساخت فایل اکسل کامل یک پرونده مغایرت (چند شیت)."""
    theme = get_theme(meta.get("theme_id"))
    color = theme["primary"].lstrip("#").upper()
    accent = theme["accent"].lstrip("#").upper()

    workbook = Workbook()
    summary = workbook.active
    summary.title = "خلاصه"
    _summary_sheet(summary, meta, result, color, accent)

    for key in ("his_only", "insurance_only", "matched", "duplicate", "service_only", "financial"):
        if key == "financial":
            rows = build_financial_rows(result.get("rows", {}))
        else:
            rows = result.get("rows", {}).get(key, [])
        if key in ("service_only", "financial") and not rows:
            continue
        sheet = workbook.create_sheet(SHEET_SHORT[key])
        columns = RECON_COLUMNS[key]
        next_row = _title_block(
            sheet,
            SHEET_TITLES[key],
            [
                f"{meta.get('hospital_name', '')} | پزشک: {meta.get('doctor_name', '—')} | دوره: {meta.get('period_label', '—')}",
                f"تعداد ردیف: {len(rows)} | تاریخ تهیه: {meta.get('generated_at', '')}",
            ],
            len(columns),
            color,
        )
        _write_table(
            sheet,
            columns,
            rows,
            start_row=next_row + 1,
            color=color,
            number_columns=("national_code", "duplicate_count", "jalali_date") + MONEY_KEYS,
            empty_message="برای این بخش موردی ثبت نشده است؛ یعنی مغایرتی در این دسته وجود ندارد.",
        )
        _page_setup(sheet)

    # شیت راهنما
    guide = workbook.create_sheet("راهنما")
    guide.sheet_view.rightToLeft = True
    guide.column_dimensions["A"].width = 4
    guide.column_dimensions["B"].width = 110
    lines = [
        ("", "راهنمای خواندن این گزارش"),
        ("", ""),
        ("۱", "شیت «HIS بدون بیمه»: خدماتی که در فایل HIS ثبت شده‌اند اما در گزارش بیمه دیده نمی‌شوند."),
        ("۲", "شیت «بیمه بدون HIS»: خدماتی که بیمه ثبت کرده اما در فایل HIS وجود ندارد."),
        ("۳", "شیت «مطابق»: ویزیت‌هایی که در هر دو سامانه ثبت شده‌اند و پس از حذف موارد تکراری باقی مانده‌اند."),
        ("۴", "شیت «تکراری»: بیمار در یک روز بیش از یک ویزیت/دارو/پاراکلینیک داشته است. خدمات پزشکی از این قاعده مستثناست."),
        ("۵", "شیت «خدمات HIS»: خدمات پزشکی که ذاتاً معادل نسخه در بیمه ندارند و به‌صورت جداگانه گزارش شده‌اند."),
        ("۶", "شیت «حسابرسی مالی»: همه مغایرت‌ها همراه مبلغ تعرفه، سهم بیمار و سهم سازمان؛ مبلغ در معرض زیان بیمارستان مجموع سهم سازمان ردیف‌های بدون پوشش بیمه است."),
        ("", ""),
        ("", "نکته: تاریخ‌ها شمسی و بر اساس ماه/سال انتخاب‌شده در برنامه هستند."),
    ]
    for idx, (marker, text) in enumerate(lines, start=1):
        a = guide.cell(row=idx, column=1, value=marker)
        b = guide.cell(row=idx, column=2, value=_safe(text))
        a.font = Font(name=FONT_NAME, size=10, bold=True, color=color)
        a.alignment = Alignment(horizontal="center", vertical="center")
        b.font = Font(name=FONT_NAME, size=13 if idx == 1 else 10, bold=idx == 1,
                      color=color if idx == 1 else "1E293B")
        b.alignment = Alignment(horizontal="right", vertical="center", wrap_text=True)
        guide.row_dimensions[idx].height = 24 if idx > 1 else 30

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output)
    return output


def workbook_bytes(workbook: Workbook) -> bytes:
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def write_report_workbook(
    report: dict,
    *,
    hospital_name: str,
    period_label: str,
    theme_id: str | None = None,
    generated_at: str = "",
) -> bytes:
    """خروجی اکسل یک گزارش تحلیلی (جدول + داده‌ی نمودار)."""
    theme = get_theme(theme_id)
    color = theme["primary"].lstrip("#").upper()
    accent = theme["accent"].lstrip("#").upper()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "گزارش"

    columns = report.get("columns", [])
    rows = report.get("rows", [])
    col_defs = [(c["key"], c["label"], c.get("width", 20)) for c in columns]

    subtitle = [report.get("description", ""), period_label]
    if report.get("summary"):
        subtitle.append(report["summary"])
    next_row = _title_block(sheet, report.get("title", "گزارش"), [s for s in subtitle if s], len(col_defs), color)
    _write_table(
        sheet,
        col_defs,
        rows,
        start_row=next_row + 1,
        color=color,
        number_columns=tuple(c["key"] for c in columns if c.get("align") == "center"),
        money_columns=tuple(c["key"] for c in columns if c.get("type") == "money"),
    )
    sheet.cell(row=1, column=1).value = _safe(f"{report.get('title', 'گزارش')} — {hospital_name}")
    _page_setup(sheet)

    series = report.get("series") or []
    if series and rows:
        data_sheet = workbook.create_sheet("داده نمودار")
        data_sheet.sheet_view.rightToLeft = True
        header = ["دسته"] + [s.get("label", s.get("key")) for s in series]
        for idx, label in enumerate(header, start=1):
            cell = data_sheet.cell(row=1, column=idx, value=label)
            cell.font = Font(name=FONT_NAME, size=10, bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor=color)
            cell.alignment = Alignment(horizontal="center")
        label_key = report.get("label_key") or (columns[0]["key"] if columns else "label")
        for r, row in enumerate(rows, start=2):
            data_sheet.cell(row=r, column=1, value=_safe(row.get(label_key, "")))
            for c, s in enumerate(series, start=2):
                data_sheet.cell(row=r, column=c, value=_safe(row.get(s.get("key"), 0)))
        for idx in range(1, len(header) + 1):
            data_sheet.column_dimensions[get_column_letter(idx)].width = 24

    meta_sheet = workbook.create_sheet("مشخصات")
    meta_sheet.sheet_view.rightToLeft = True
    meta_sheet.column_dimensions["A"].width = 26
    meta_sheet.column_dimensions["B"].width = 60
    items = [
        ("بیمارستان", hospital_name),
        ("گزارش", report.get("title", "")),
        ("بازه", period_label),
        ("تاریخ تهیه", generated_at or datetime.now().strftime("%Y-%m-%d %H:%M")),
        ("تعداد ردیف", len(rows)),
    ]
    for r, (label, value) in enumerate(items, start=1):
        meta_sheet.cell(row=r, column=1, value=label).font = Font(name=FONT_NAME, bold=True, color=color)
        meta_sheet.cell(row=r, column=2, value=_safe(value)).font = Font(name=FONT_NAME)

    return workbook_bytes(workbook)


def write_template_workbook(kind: str, theme_id: str | None = None) -> bytes:
    """قالب خالی برای بارگذاری داده (HIS یا بیمه)."""
    theme = get_theme(theme_id)
    color = theme["primary"].lstrip("#").upper()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "قالب"

    if kind == "his":
        headers = [
            "نام پزشک", "نام و نام خانوادگی بیمار", "کد ملی بیمار", "تاریخ ویزیت",
            "نوع خدمت", "مبلغ تعرفه", "مبلغ سهم بیمار", "مبلغ سهم سازمان",
        ]
        example = [
            "دکتر علیرضا محمدی", "علی رضایی", "0012345678", "15/09", "ویزیت",
            2500000, 500000, 2000000,
        ]
        note = (
            "تاریخ در فایل HIS می‌تواند روز/ماه یا کامل باشد؛ سال از انتخاب کاربر در برنامه گرفته می‌شود. "
            "مبلغ تعرفه، سهم بیمار و سهم سازمان به ریال وارد شوند."
        )
    else:
        headers = [
            "نام پزشک", "نام و نام خانوادگی بیمار", "کد ملی بیمار", "تاریخ ویزیت",
            "نوع خدمت", "کد رهگیری",
        ]
        example = [
            "دکتر علیرضا محمدی", "علی رضایی", "0012345678", "1403/09/15", "ویزیت", "1234567890",
        ]
        note = "تاریخ نسخه به‌صورت شمسی کامل (سال/ماه/روز) وارد می‌شود؛ کد رهگیری برای حسابرسی مالی استفاده می‌شود."

    sheet.sheet_view.rightToLeft = True
    for idx, header in enumerate(headers, start=1):
        cell = sheet.cell(row=1, column=idx, value=header)
        cell.font = Font(name=FONT_NAME, size=11, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=color)
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = BORDER
        sheet.column_dimensions[get_column_letter(idx)].width = 26
    sheet.row_dimensions[1].height = 28
    for idx, value in enumerate(example, start=1):
        cell = sheet.cell(row=2, column=idx, value=_safe(value))
        cell.font = Font(name=FONT_NAME, size=10)
        cell.alignment = Alignment(horizontal="center")
        cell.border = BORDER
    sheet.cell(row=4, column=1, value=_safe(note)).font = Font(
        name=FONT_NAME, size=9, italic=True, color="64748B"
    )
    sheet.freeze_panes = "A2"
    return workbook_bytes(workbook)
