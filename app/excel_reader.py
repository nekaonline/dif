"""خواندن فایل‌های اکسل (xlsx/xlsm) و (xls) به ساختار ساده‌ی ردیف‌ها."""
from __future__ import annotations

from pathlib import Path

from .columns import ParseError

SUPPORTED_EXTENSIONS = (".xlsx", ".xlsm", ".xls")


def read_excel_rows(path: str | Path) -> tuple[list[list], str]:
    """خواندن اولین صفحه‌ی پرمحتوا و برگرداندن ردیف‌ها + نام صفحه."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ParseError(
            f"فرمت فایل «{ext}» پشتیبانی نمی‌شود.",
            "فقط فایل‌های Excel با پسوند xlsx یا xls قابل بارگذاری هستند.",
        )
    if not path.exists():
        raise ParseError("فایل بارگذاری‌شده پیدا نشد.")

    if ext == ".xls":
        return _read_xls(path)
    return _read_xlsx(path)


def _read_xlsx(path: Path) -> tuple[list[list], str]:
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(filename=str(path), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise ParseError(
            "خواندن فایل اکسل ممکن نشد. فایل ممکن است خراب یا رمزدار باشد.",
            str(exc),
        ) from exc

    try:
        best_rows: list[list] = []
        best_count = -1
        best_name = ""
        for sheet in workbook.worksheets:
            rows = [list(row) for row in sheet.iter_rows(values_only=True)]
            non_empty = sum(1 for r in rows if any(v not in (None, "") for v in r))
            if non_empty > best_count:
                best_rows, best_count, best_name = rows, non_empty, sheet.title
        return _trim(best_rows), best_name
    finally:
        workbook.close()


def _read_xls(path: Path) -> tuple[list[list], str]:
    try:
        import xlrd
    except ImportError as exc:  # pragma: no cover
        raise ParseError("پشتیبانی از فایل xls نصب نشده است (بسته xlrd).") from exc

    try:
        book = xlrd.open_workbook(str(path))
    except Exception as exc:  # noqa: BLE001
        raise ParseError(
            "خواندن فایل xls ممکن نشد. لطفاً فایل را در Excel به xlsx ذخیره کنید.",
            str(exc),
        ) from exc

    best_rows: list[list] = []
    best_name = ""
    for sheet in book.sheets():
        rows = []
        for r in range(sheet.nrows):
            row = []
            for c in range(sheet.ncols):
                cell = sheet.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        row.append(xlrd.xldate_as_datetime(cell.value, book.datemode))
                        continue
                    except Exception:  # noqa: BLE001
                        pass
                if cell.ctype == xlrd.XL_CELL_NUMBER and float(cell.value).is_integer():
                    row.append(int(cell.value))
                else:
                    row.append(cell.value)
            rows.append(row)
        non_empty = sum(1 for r in rows if any(v not in (None, "") for v in r))
        if non_empty > sum(1 for r in best_rows if any(v not in (None, "") for v in r)):
            best_rows, best_name = rows, sheet.name
    return _trim(best_rows), best_name


def _trim(rows: list[list]) -> list[list]:
    """حذف ردیف‌های کاملاً خالی انتهای فایل و ستون‌های خالی انتهایی."""
    while rows and all(v in (None, "") for v in rows[-1]):
        rows.pop()
    width = max((len(r) for r in rows), default=0)
    trimmed = []
    for row in rows:
        row = list(row) + [None] * (width - len(row))
        while row and row[-1] in (None, ""):
            row.pop()
        trimmed.append(row)
    return trimmed


def list_sheets(path: str | Path) -> list[str]:
    path = Path(path)
    if path.suffix.lower() == ".xls":
        import xlrd

        return xlrd.open_workbook(str(path)).sheet_names()
    from openpyxl import load_workbook

    workbook = load_workbook(filename=str(path), read_only=True)
    try:
        return workbook.sheetnames
    finally:
        workbook.close()
