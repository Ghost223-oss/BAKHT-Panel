from __future__ import annotations

import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

load_dotenv()

APP_NAME = os.getenv("APP_NAME", "BAKHT Panel")
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", "./data/bakht.db"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("bakht")


def initialize_database() -> None:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_meta (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    logger.info("BAKHT database initialized")
    yield


app = FastAPI(
    title=APP_NAME,
    version="0.1.0",
    description="BAKHT Xray management panel API",
    lifespan=lifespan,
)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def home() -> str:
    return """<!doctype html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#101827">
  <title>BAKHT Panel</title>
  <style>
    *{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;
    background:radial-gradient(ellipse at top,#1b3655 0,#101827 55%,#090e18 100%);
    color:#e8eef8;font-family:Tahoma,Arial,sans-serif;padding:24px}
    main{width:min(680px,100%);padding:36px;border:1px solid #31445e;border-radius:22px;
    background:#111d2dcc;box-shadow:0 24px 80px #0007}
    .logo{font-size:13px;letter-spacing:4px;color:#6ee7f9;font-weight:bold}
    h1{font-size:34px;margin:18px 0 12px}p{color:#b7c5d8;line-height:2}
    .status{display:inline-flex;gap:9px;align-items:center;padding:9px 14px;
    border:1px solid #285c51;border-radius:30px;color:#8de3c0;background:#12352f}
    .dot{width:8px;height:8px;border-radius:50%;background:#4adea5}
    small{display:block;margin-top:26px;color:#71839b}
  </style>
</head>
<body><main>
  <div class="logo">B A K H T</div>
  <h1>پنل مدیریت باخت</h1>
  <div class="status"><span class="dot"></span> هسته برنامه فعال است</div>
  <p>زیرساخت اولیه با موفقیت اجرا شده است. بخش‌های مدیریت کاربران، اتصال Xray،
  اشتراک‌ها و پایش سرورها در مراحل بعدی توسعه اضافه می‌شوند.</p>
  <small>نسخه توسعه 0.1.0</small>
</main></body></html>"""


@app.get("/health")
async def health() -> JSONResponse:
    try:
        with sqlite3.connect(DATABASE_PATH) as connection:
            connection.execute("SELECT 1").fetchone()
        return JSONResponse(
            {
                "status": "ok",
                "application": "BAKHT Panel",
                "version": "0.1.0",
                "database": "connected",
            }
        )
    except sqlite3.Error:
        logger.exception("Database health check failed")
        return JSONResponse(
            {"status": "error", "database": "unavailable"},
            status_code=503,
        )


@app.get("/api/version")
async def version() -> dict[str, str]:
    return {"name": APP_NAME, "version": "0.1.0", "stage": "foundation"}
