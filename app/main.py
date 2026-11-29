from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import secrets
import sqlite3
import time
from urllib.parse import urlsplit
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from .xui import XUIError, fetch_xui_snapshot

load_dotenv()

APP_NAME = os.getenv("APP_NAME", "BAKHT Panel")
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", "./data/bakht.db"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
ADMIN_USERNAME = os.getenv("BAKHT_ADMIN_USERNAME", "")
ADMIN_PASSWORD = os.getenv("BAKHT_ADMIN_PASSWORD", "")
SECRET_KEY = os.getenv("BAKHT_SECRET_KEY", "")
COOKIE_SECURE = os.getenv("BAKHT_COOKIE_SECURE", "false").lower() == "true"
SESSION_COOKIE = "bakht_session"
LOGIN_MAX_FAILURES = max(3, int(os.getenv("BAKHT_LOGIN_MAX_FAILURES", "5")))
LOGIN_WINDOW_SECONDS = max(60, int(os.getenv("BAKHT_LOGIN_WINDOW_SECONDS", "900")))
LOGIN_BLOCK_SECONDS = max(60, int(os.getenv("BAKHT_LOGIN_BLOCK_SECONDS", "900")))

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("bakht")


def initialize_database() -> None:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS login_attempts (
                attempt_key TEXT PRIMARY KEY,
                window_started INTEGER NOT NULL,
                failures INTEGER NOT NULL DEFAULT 0,
                blocked_until INTEGER NOT NULL DEFAULT 0
            )
        """)
        connection.commit()


def audit(event_type: str, detail: str = "") -> None:
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            "INSERT INTO audit_events(event_type, detail) VALUES (?, ?)",
            (event_type, detail[:300]),
        )
        connection.commit()


def sign_session(username: str, expires: int) -> str:
    payload = f"{username}:{expires}"
    signature = hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).digest()
    token = base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")
    sig = base64.urlsafe_b64encode(signature).decode().rstrip("=")
    return f"{token}.{sig}"


def verify_session(token: str | None) -> str | None:
    if not token or not SECRET_KEY:
        return None
    try:
        encoded, supplied_sig = token.split(".", 1)
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = base64.urlsafe_b64decode(padded.encode()).decode()
        username, expires_text = payload.rsplit(":", 1)
        expires = int(expires_text)
        expected = sign_session(username, expires).split(".", 1)[1]
        if expires < int(time.time()) or not hmac.compare_digest(supplied_sig, expected):
            return None
        if not hmac.compare_digest(username, ADMIN_USERNAME):
            return None
        return username
    except (ValueError, UnicodeError):
        return None


def require_admin(request: Request) -> str:
    username = verify_session(request.cookies.get(SESSION_COOKIE))
    if not username:
        raise HTTPException(status_code=401, detail="برای ادامه وارد شوید")
    return username


def ensure_same_origin(request: Request) -> None:
    """Reject cross-site state-changing browser requests when browser metadata exists."""
    fetch_site = request.headers.get("sec-fetch-site", "").lower()
    if fetch_site == "cross-site":
        raise HTTPException(status_code=403, detail="درخواست بین‌سایتی مجاز نیست")
    origin = request.headers.get("origin")
    if origin:
        parsed = urlsplit(origin)
        if parsed.scheme not in {"http", "https"} or parsed.netloc != request.url.netloc:
            raise HTTPException(status_code=403, detail="مبدأ درخواست معتبر نیست")


def login_attempt_key(request: Request, username: str) -> str:
    # Key by client address only so rotating usernames cannot bypass throttling.
    host = request.client.host if request.client else "unknown"
    return hmac.new(SECRET_KEY.encode(), host.encode(), hashlib.sha256).hexdigest()


def login_is_blocked(key: str) -> int:
    now = int(time.time())
    with sqlite3.connect(DATABASE_PATH) as connection:
        row = connection.execute(
            "SELECT window_started, failures, blocked_until FROM login_attempts WHERE attempt_key = ?",
            (key,),
        ).fetchone()
        if not row:
            return 0
        window_started, failures, blocked_until = row
        if blocked_until > now:
            return blocked_until - now
        if now - window_started >= LOGIN_WINDOW_SECONDS:
            connection.execute("DELETE FROM login_attempts WHERE attempt_key = ?", (key,))
            connection.commit()
        return 0


def record_login_failure(key: str) -> None:
    now = int(time.time())
    with sqlite3.connect(DATABASE_PATH) as connection:
        row = connection.execute(
            "SELECT window_started, failures FROM login_attempts WHERE attempt_key = ?",
            (key,),
        ).fetchone()
        if not row or now - row[0] >= LOGIN_WINDOW_SECONDS:
            started, failures = now, 1
        else:
            started, failures = row[0], row[1] + 1
        blocked_until = now + LOGIN_BLOCK_SECONDS if failures >= LOGIN_MAX_FAILURES else 0
        connection.execute(
            """INSERT INTO login_attempts(attempt_key, window_started, failures, blocked_until)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(attempt_key) DO UPDATE SET
                 window_started=excluded.window_started,
                 failures=excluded.failures,
                 blocked_until=excluded.blocked_until""",
            (key, started, failures, blocked_until),
        )
        connection.commit()


def clear_login_failures(key: str) -> None:
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute("DELETE FROM login_attempts WHERE attempt_key = ?", (key,))
        connection.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    if not SECRET_KEY or not ADMIN_USERNAME or not ADMIN_PASSWORD:
        logger.warning("Admin login is disabled: set BAKHT_SECRET_KEY, BAKHT_ADMIN_USERNAME and BAKHT_ADMIN_PASSWORD")
    else:
        logger.info("BAKHT admin authentication is configured")
    yield


app = FastAPI(
    title=APP_NAME,
    version="0.3.0",
    description="BAKHT Xray management panel API",
    lifespan=lifespan,
)


class LoginInput(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def home() -> str:
    return DASHBOARD_HTML


@app.post("/api/login")
async def login(data: LoginInput, request: Request, response: Response) -> dict[str, str]:
    ensure_same_origin(request)
    if not SECRET_KEY or not ADMIN_USERNAME or not ADMIN_PASSWORD:
        raise HTTPException(status_code=503, detail="ورود مدیر هنوز پیکربندی نشده است")
    attempt_key = login_attempt_key(request, data.username)
    retry_after = login_is_blocked(attempt_key)
    if retry_after:
        raise HTTPException(
            status_code=429,
            detail="تلاش‌های ورود بیش از حد مجاز است؛ کمی بعد دوباره امتحان کنید",
            headers={"Retry-After": str(retry_after)},
        )
    valid_user = hmac.compare_digest(data.username, ADMIN_USERNAME)
    valid_pass = hmac.compare_digest(data.password, ADMIN_PASSWORD)
    if not (valid_user and valid_pass):
        record_login_failure(attempt_key)
        audit("login_failed", data.username)
        retry_after = login_is_blocked(attempt_key)
        if retry_after:
            raise HTTPException(
                status_code=429,
                detail="تلاش‌های ورود بیش از حد مجاز است؛ کمی بعد دوباره امتحان کنید",
                headers={"Retry-After": str(retry_after)},
            )
        raise HTTPException(status_code=401, detail="نام کاربری یا رمز عبور اشتباه است")
    clear_login_failures(attempt_key)
    expires = int(time.time()) + 60 * 60 * 12
    response.set_cookie(
        key=SESSION_COOKIE,
        value=sign_session(ADMIN_USERNAME, expires),
        max_age=60 * 60 * 12,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        path="/",
    )
    audit("login_success", ADMIN_USERNAME)
    return {"status": "ok", "message": "ورود موفقیت‌آمیز بود"}


@app.post("/api/logout")
async def logout(response: Response, request: Request) -> dict[str, str]:
    ensure_same_origin(request)
    username = verify_session(request.cookies.get(SESSION_COOKIE))
    if username:
        audit("logout", username)
    response.delete_cookie(
        SESSION_COOKIE, path="/", httponly=True, secure=COOKIE_SECURE, samesite="strict"
    )
    return {"status": "ok"}


@app.get("/api/me")
async def me(request: Request) -> dict[str, str]:
    return {"username": require_admin(request)}


@app.get("/api/dashboard")
async def dashboard(request: Request) -> dict[str, object]:
    require_admin(request)
    with sqlite3.connect(DATABASE_PATH) as connection:
        event_count = connection.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]

    try:
        xui = await fetch_xui_snapshot()
        xui_error = None
    except XUIError as exc:
        xui = {
            "configured": True,
            "connected": False,
            "clients": 0,
            "active_clients": 0,
            "expired_clients": 0,
            "traffic_used_bytes": 0,
            "inbounds": 0,
        }
        xui_error = str(exc)

    return {
        "panel": "BAKHT",
        "version": "0.3.0",
        "clients": xui["clients"],
        "active_clients": xui["active_clients"],
        "expired_clients": xui["expired_clients"],
        "traffic_used_bytes": xui["traffic_used_bytes"],
        "inbounds": xui["inbounds"],
        "xui_connected": xui["connected"],
        "xray_connected": False,
        "audit_events": event_count,
        "notice": xui_error or xui["notice"],
    }

@app.get("/health")
async def health() -> JSONResponse:
    try:
        with sqlite3.connect(DATABASE_PATH) as connection:
            connection.execute("SELECT 1").fetchone()
        return JSONResponse({"status": "ok", "application": APP_NAME, "version": "0.3.0", "database": "connected"})
    except sqlite3.Error:
        logger.exception("Database health check failed")
        return JSONResponse({"status": "error", "database": "unavailable"}, status_code=503)


@app.get("/api/version")
async def version() -> dict[str, str]:
    return {"name": APP_NAME, "version": "0.3.0", "stage": "readonly-3x-ui-integration"}


DASHBOARD_HTML = r"""<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#0b1220"><title>BAKHT | پنل مدیریت</title>
<style>
:root{color-scheme:dark;--bg:#0b1220;--panel:#111c2e;--panel2:#152238;--line:#263750;--muted:#91a2b9;--text:#edf4ff;--cyan:#54d7e8;--green:#55d6a3;--red:#ff7885}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 85% -15%,#193b59 0,transparent 42%),var(--bg);color:var(--text);font-family:Tahoma,Arial,sans-serif;min-height:100vh}
button,input{font:inherit}.hidden{display:none!important}.shell{min-height:100vh;display:flex}.side{width:245px;padding:27px 18px;background:#0d1727d9;border-left:1px solid var(--line);display:flex;flex-direction:column;gap:28px}.brand{display:flex;align-items:center;gap:12px;padding:4px 8px}.mark{width:42px;height:42px;border-radius:14px;display:grid;place-items:center;background:linear-gradient(145deg,#48d7e5,#247aab);color:#061321;font-weight:900;font-size:18px;box-shadow:0 8px 28px #32b9d533}.brand b{letter-spacing:3px;font-size:16px}.brand small{display:block;color:var(--muted);letter-spacing:0;margin-top:5px}.nav-label{font-size:10px;color:#6e819b;padding:0 12px;margin-bottom:8px}.nav a{display:flex;align-items:center;gap:12px;color:#9eafc5;text-decoration:none;padding:13px 12px;border-radius:11px;font-size:13px;margin:3px 0}.nav a.active,.nav a:hover{background:#1b3048;color:#e9fbff}.nav a.active{box-shadow:inset -2px 0 var(--cyan)}.nav-icon{width:19px;text-align:center;color:var(--cyan);font-size:17px}.side-foot{margin-top:auto;border:1px solid var(--line);background:#111e30;border-radius:13px;padding:13px;color:var(--muted);font-size:11px;line-height:2}.main{flex:1;min-width:0;padding:30px clamp(18px,4vw,48px)}.top{display:flex;align-items:center;justify-content:space-between;gap:18px;margin-bottom:30px}.eyebrow{color:var(--cyan);font-size:11px;letter-spacing:2px}.top h1{font-size:23px;margin:8px 0 0}.profile{display:flex;align-items:center;gap:11px;color:#c9d6e7;font-size:12px}.avatar{width:38px;height:38px;border:1px solid #36516d;border-radius:50%;display:grid;place-items:center;background:#1a3049;color:var(--cyan)}.btn{border:1px solid var(--line);background:#18283e;color:#dce8f8;padding:10px 14px;border-radius:10px;cursor:pointer}.btn:hover{border-color:#4a8299}.btn.primary{background:linear-gradient(110deg,#39bfd2,#3287b7);color:#06141d;border:0;font-weight:bold}.notice{border:1px solid #705c35;background:#302817;color:#f0d59a;padding:14px 16px;border-radius:12px;font-size:12px;line-height:1.9;margin-bottom:22px}.section-head{display:flex;justify-content:space-between;align-items:center;margin:25px 0 14px}.section-head h2{font-size:15px;margin:0}.section-head span{font-size:11px;color:var(--muted)}.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}.stat{background:linear-gradient(145deg,#142238,#101a2a);border:1px solid var(--line);border-radius:15px;padding:18px;min-height:130px}.stat-top{display:flex;justify-content:space-between;color:var(--muted);font-size:11px}.stat-icon{width:30px;height:30px;border-radius:9px;display:grid;place-items:center;background:#20354c;color:var(--cyan);font-size:16px}.stat strong{display:block;font-size:27px;margin:18px 0 7px;letter-spacing:.5px}.stat small{color:#778da8;font-size:10px}.lower{display:grid;grid-template-columns:1.4fr 1fr;gap:15px;margin-top:16px}.panel{border:1px solid var(--line);border-radius:15px;background:#111d2e;padding:19px;min-height:180px}.panel h3{font-size:13px;margin:0 0 18px}.server-row{display:flex;justify-content:space-between;align-items:center;padding:12px 0;border-bottom:1px solid #24344a;font-size:12px}.server-row:last-child{border:0}.pill{border-radius:20px;padding:5px 9px;font-size:10px;background:#3b2c1c;color:#f1c47e}.pill.off{background:#39232b;color:#ff9da7}.empty{color:var(--muted);font-size:12px;line-height:2}.login-wrap{min-height:100vh;display:grid;place-items:center;padding:20px}.login-card{width:min(430px,100%);border:1px solid #2b405b;border-radius:22px;padding:32px;background:#111d2eeF;box-shadow:0 28px 100px #0008}.login-card .brand{padding:0;margin-bottom:30px}.login-card h1{font-size:22px;margin:0 0 8px}.login-card p{font-size:12px;color:var(--muted);line-height:2;margin:0 0 25px}.field{display:block;margin:16px 0}.field span{display:block;color:#aebed1;font-size:11px;margin-bottom:9px}.field input{width:100%;background:#0b1524;border:1px solid #2b405b;border-radius:10px;padding:13px;color:white;outline:none}.field input:focus{border-color:var(--cyan)}.login-card .btn{width:100%;margin-top:8px;padding:13px}.error{color:#ff9da7;font-size:11px;margin-top:14px;min-height:18px}.login-foot{text-align:center;color:#62768f;font-size:10px;margin-top:22px}
@media(max-width:950px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.lower{grid-template-columns:1fr}}@media(max-width:650px){.side{width:65px;padding:18px 8px}.brand{padding:0;justify-content:center}.brand div:last-child,.nav-label,.nav a span:last-child,.side-foot{display:none}.nav a{justify-content:center;padding:13px 5px}.main{padding:22px 14px}.top h1{font-size:18px}.profile .who{display:none}.grid{gap:9px}.stat{padding:13px;min-height:115px}.stat strong{font-size:22px}}
</style>
</head>
<body>
<div id="login" class="login-wrap hidden"><form id="loginForm" class="login-card">
<div class="brand"><div class="mark">B</div><div><b>BAKHT</b><small>XRAY MANAGEMENT</small></div></div>
<h1>خوش آمدید</h1><p>برای ورود به پنل مدیریت باخت، اطلاعات مدیر را وارد کنید.</p>
<label class="field"><span>نام کاربری</span><input id="username" autocomplete="username" required></label>
<label class="field"><span>رمز عبور</span><input id="password" type="password" autocomplete="current-password" required></label>
<button class="btn primary" type="submit">ورود به پنل</button><div id="loginError" class="error"></div>
<div class="login-foot">BAKHT PANEL · نسخه توسعه 0.3.0</div></form></div>
<div id="app" class="shell hidden">
<aside class="side"><div class="brand"><div class="mark">B</div><div><b>BAKHT</b><small>CONTROL CENTER</small></div></div>
<div class="nav"><div class="nav-label">مدیریت اصلی</div>
<a class="active" href="#"><span class="nav-icon">⌂</span><span>داشبورد</span></a>
<a href="#" data-soon="مدیریت کاربران"><span class="nav-icon">♙</span><span>کاربران</span></a>
<a href="#" data-soon="اشتراک‌ها"><span class="nav-icon">▤</span><span>اشتراک‌ها</span></a>
<a href="#" data-soon="سرورها"><span class="nav-icon">▦</span><span>سرورها و Xray</span></a>
<div class="nav-label" style="margin-top:25px">سیستم</div>
<a href="#" data-soon="گزارش‌ها"><span class="nav-icon">▥</span><span>گزارش‌ها</span></a>
<a href="#" data-soon="تنظیمات"><span class="nav-icon">⚙</span><span>تنظیمات</span></a></div>
<div class="side-foot">نسخه 0.3.0<br>زیرساخت اولیه فعال است<br>اتصال 3X-UI در انتظار تنظیم</div></aside>
<main class="main"><header class="top"><div><div class="eyebrow">BAKHT / CONTROL CENTER</div><h1>داشبورد مدیریت</h1></div><div class="profile"><div class="avatar">مد</div><span class="who">مدیر سیستم</span><button id="logout" class="btn">خروج</button></div></header>
<div id="notice" class="notice">در حال دریافت وضعیت سامانه…</div>
<div class="section-head"><h2>نمای کلی سامانه</h2><span>اطلاعات زنده از پایگاه داده</span></div>
<div class="grid">
<div class="stat"><div class="stat-top"><span>کل کاربران</span><span class="stat-icon">♙</span></div><strong id="clients">—</strong><small>حساب‌های ثبت‌شده</small></div>
<div class="stat"><div class="stat-top"><span>کاربران فعال</span><span class="stat-icon">✓</span></div><strong id="active">—</strong><small>اشتراک‌های فعال</small></div>
<div class="stat"><div class="stat-top"><span>منقضی‌شده</span><span class="stat-icon">◷</span></div><strong id="expired">—</strong><small>نیازمند تمدید</small></div>
<div class="stat"><div class="stat-top"><span>مصرف ترافیک</span><span class="stat-icon">⇅</span></div><strong id="traffic">—</strong><small>مجموع مصرف کاربران</small></div>
</div>
<div class="lower"><section class="panel"><h3>وضعیت سرویس‌ها</h3><div class="server-row"><span>هسته پنل BAKHT</span><span class="pill" id="panelState">در حال بررسی</span></div><div class="server-row"><span>پایگاه داده</span><span class="pill" id="dbState">در حال بررسی</span></div><div class="server-row"><span>اتصال 3X-UI</span><span class="pill off" id="xrayState">متصل نیست</span></div></section>
<section class="panel"><h3>رویدادهای اخیر</h3><div class="empty" id="events">رویدادهای مدیریتی پس از فعال‌سازی ثبت می‌شوند.</div></section></div>
<div class="section-head"><h2>دسترسی سریع</h2><span>بخش‌های در حال توسعه</span></div><section class="panel"><div class="empty">مدیریت کاربران، ساخت کانفیگ، لینک اشتراک، QR Code، محدودیت حجم و زمان، و نگهبان‌های پایش در گام‌های بعدی به این پنل متصل خواهند شد.</div></section>
</main></div>
<script>
const $=id=>document.getElementById(id);
async function api(path,options={}){const r=await fetch(path,{...options,headers:{'Content-Type':'application/json',...(options.headers||{})},credentials:'same-origin'});let d={};try{d=await r.json()}catch{}if(!r.ok)throw new Error(d.detail||'خطا در ارتباط با سرور');return d}
function showLogin(){$('app').classList.add('hidden');$('login').classList.remove('hidden')}
function showApp(){$('login').classList.add('hidden');$('app').classList.remove('hidden')}
function bytes(n){if(!n)return '۰ بایت';const u=['بایت','KB','MB','GB','TB'];let i=0;while(n>=1024&&i<u.length-1){n/=1024;i++}return n.toFixed(1)+' '+u[i]}
async function loadDashboard(){const d=await api('/api/dashboard');$('clients').textContent=d.clients.toLocaleString('fa-IR');$('active').textContent=d.active_clients.toLocaleString('fa-IR');$('expired').textContent=d.expired_clients.toLocaleString('fa-IR');$('traffic').textContent=bytes(d.traffic_used_bytes);$('notice').textContent=d.notice;$('xrayState').textContent=d.xui_connected?'متصل':'متصل نیست';$('xrayState').className=d.xui_connected?'pill':'pill off';$('events').textContent='تعداد رویدادهای ثبت‌شده: '+d.audit_events.toLocaleString('fa-IR');$('panelState').textContent='فعال';$('dbState').textContent='متصل'}
async function boot(){try{await api('/api/me');showApp();await loadDashboard()}catch(e){showLogin()}}
$('loginForm').addEventListener('submit',async e=>{e.preventDefault();$('loginError').textContent='';try{await api('/api/login',{method:'POST',body:JSON.stringify({username:$('username').value,password:$('password').value})});$('password').value='';showApp();await loadDashboard()}catch(err){$('loginError').textContent=err.message}});
$('logout').addEventListener('click',async()=>{try{await api('/api/logout',{method:'POST'})}finally{showLogin()}});
document.querySelectorAll('[data-soon]').forEach(a=>a.addEventListener('click',e=>{e.preventDefault();$('notice').textContent='بخش «'+a.dataset.soon+'» در مرحله توسعه قرار دارد.'}));
boot();
</script></body></html>"""
