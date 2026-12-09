"""نقطه ورود برنامه وب (FastAPI)."""
from __future__ import annotations

import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .backups import run_auto_backup
from .config import APP_NAME, APP_VERSION, BASE_DIR, LOG_DIR, ensure_dirs
from .db import init_db
from .recon_service import cleanup_temp
from .routers import audit, auth, backups_api, catalog, dashboard, doctors, meta, recon, reports, settings_api, users

STATIC_DIR = BASE_DIR / "static"
logger = logging.getLogger("dif")


def _setup_logging() -> None:
    ensure_dirs()
    handler = logging.FileHandler(LOG_DIR / "app.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler, logging.StreamHandler()])


def _scheduler_loop(stop_event: threading.Event) -> None:
    """پشتیبان‌گیری خودکار و پاک‌سازی فایل‌های موقت."""
    time.sleep(20)
    while not stop_event.is_set():
        try:
            record = run_auto_backup()
            if record:
                logger.info("پشتیبان خودکار ساخته شد: %s", record.filename)
        except Exception as exc:  # noqa: BLE001
            logger.warning("پشتیبان خودکار انجام نشد: %s", exc)
        try:
            cleanup_temp()
        except Exception as exc:  # noqa: BLE001
            logger.warning("پاک‌سازی فایل‌های موقت انجام نشد: %s", exc)
        stop_event.wait(15 * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _setup_logging()
    logger.info("راه‌اندازی %s نسخه %s", APP_NAME, APP_VERSION)
    seed_demo = os.environ.get("DIF_SEED_DEMO", "1") != "0"
    init_db(seed_demo=seed_demo)
    cleanup_temp()
    stop_event = threading.Event()
    thread = threading.Thread(target=_scheduler_loop, args=(stop_event,), daemon=True)
    thread.start()
    yield
    stop_event.set()
    logger.info("خاموش شدن برنامه")


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

for module in (auth, users, doctors, meta, settings_api, catalog, recon, reports, dashboard, backups_api, audit):
    app.include_router(module.router)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    errors = exc.errors()
    message = "اطلاعات ارسالی کامل یا معتبر نیست."
    if errors:
        first = errors[0]
        field = ".".join(str(part) for part in first.get("loc", [])[1:])
        message = f"{message} (فیلد: {field})"
    return JSONResponse(status_code=422, content={"detail": message})


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    icon = STATIC_DIR / "favicon.svg"
    if icon.exists():
        return FileResponse(icon, media_type="image/svg+xml")
    return JSONResponse(status_code=404, content={"detail": "not found"})


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}
