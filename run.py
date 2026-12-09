#!/usr/bin/env python3
"""اجرای برنامه.

مثال:
    python run.py                 # روی همه‌ی کارت‌های شبکه، پورت 8000
    python run.py --port 9000
    python run.py --no-demo       # بدون ساخت داده‌های نمونه
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))


def main() -> None:
    parser = argparse.ArgumentParser(description="سامانه مغایرت‌گیری ویزیت پزشکان")
    parser.add_argument("--host", default=os.environ.get("DIF_HOST", "0.0.0.0"), help="آدرس اتصال")
    parser.add_argument("--port", type=int, default=int(os.environ.get("DIF_PORT", "8000")), help="پورت")
    parser.add_argument("--reload", action="store_true", help="حالت توسعه (بارگذاری خودکار)")
    parser.add_argument("--no-demo", action="store_true", help="ساخت داده نمونه در اولین اجرا انجام نشود")
    args = parser.parse_args()

    os.environ.setdefault("DIF_SEED_DEMO", "0" if args.no_demo else "1")
    try:
        import uvicorn
    except ImportError:
        print("بسته uvicorn نصب نیست. ابتدا دستور: pip install -r requirements.txt را اجرا کنید.")
        raise SystemExit(1)

    print("=" * 60)
    print(" سامانه مغایرت‌گیری ویزیت پزشکان")
    print(f" آدرس: http://localhost:{args.port}")
    print(" کاربر پیش‌فرض: admin / admin123 (پس از ورود تغییر دهید)")
    print("=" * 60)
    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
