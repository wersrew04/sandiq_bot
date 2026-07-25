import asyncio
import hmac
from fastapi import FastAPI, Request, Form, Depends, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from pathlib import Path
import database as db
from config import WEB_PASSWORD, WEB_SECRET, ADMIN_IDS
from bot_instance import bot
from typing import Optional

app = FastAPI(title="Sandiq Bot Admin", docs_url=None, redoc_url=None)
app.add_middleware(SessionMiddleware, secret_key=WEB_SECRET)

BASE = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")


def require_login(request: Request):
    if not request.session.get("logged_in"):
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/login"}
        )
    return True


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if request.session.get("logged_in"):
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@app.post("/login")
async def login_post(request: Request, password: str = Form(...)):
    if hmac.compare_digest(password, WEB_PASSWORD):
        request.session["logged_in"] = True
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request, "error": "Noto'g'ri parol!"})


@app.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=302)


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, _: bool = Depends(require_login)):
    stats = await db.get_stats()
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "stats": stats,
        "page": "dashboard"
    })


@app.get("/users", response_class=HTMLResponse)
async def users_page(request: Request, q: str = "", _: bool = Depends(require_login)):
    if q:
        users = await db.search_user(q)
    else:
        users = await db.get_all_users(limit=50)
    return templates.TemplateResponse("users.html", {
        "request": request,
        "users": users,
        "q": q,
        "page": "users"
    })


@app.post("/users/{user_id}/balance")
async def set_user_balance(request: Request, user_id: int, balance: int = Form(...), _: bool = Depends(require_login)):
    await db.set_balance(user_id, balance)
    return RedirectResponse(f"/users?q={user_id}", status_code=302)


@app.post("/users/{user_id}/opens")
async def add_user_opens(request: Request, user_id: int, count: int = Form(...), _: bool = Depends(require_login)):
    await db.add_free_opens(user_id, count)
    return RedirectResponse(f"/users?q={user_id}", status_code=302)


@app.post("/users/{user_id}/block")
async def block_user_web(request: Request, user_id: int, _: bool = Depends(require_login)):
    await db.block_user(user_id, True)
    return RedirectResponse(f"/users?q={user_id}", status_code=302)


@app.post("/users/{user_id}/unblock")
async def unblock_user_web(request: Request, user_id: int, _: bool = Depends(require_login)):
    await db.block_user(user_id, False)
    return RedirectResponse(f"/users?q={user_id}", status_code=302)


@app.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request, _: bool = Depends(require_login)):
    settings = {
        "min_withdraw": await db.get_setting("min_withdraw", "10000"),
        "min_referrals_withdraw": await db.get_setting("min_referrals_withdraw", "10"),
        "default_free_opens": await db.get_setting("default_free_opens", "3"),
        "referral_bonus": await db.get_setting("referral_bonus", "500"),
        "referral_extra_opens": await db.get_setting("referral_extra_opens", "2"),
        "extra_open_condition": await db.get_setting("extra_open_condition", "referral"),
        "channel_id": await db.get_setting("channel_id", ""),
        "channel_username": await db.get_setting("channel_username", ""),
        "channel_required": await db.get_setting("channel_required", "0"),
        "extra_channel_id": await db.get_setting("extra_channel_id", ""),
        "extra_channel_username": await db.get_setting("extra_channel_username", ""),
        "channel_condition_opens": await db.get_setting("channel_condition_opens", "2"),
    }
    return templates.TemplateResponse("settings.html", {
        "request": request,
        "s": settings,
        "page": "settings"
    })


@app.post("/settings")
async def settings_save(request: Request, _: bool = Depends(require_login)):
    form = await request.form()
    keys = [
        "min_withdraw", "min_referrals_withdraw", "default_free_opens",
        "referral_bonus", "referral_extra_opens", "extra_open_condition",
        "channel_id", "channel_username", "channel_required",
        "extra_channel_id", "extra_channel_username", "channel_condition_opens"
    ]
    for k in keys:
        if k in form:
            await db.set_setting(k, str(form[k]))
    return RedirectResponse("/settings?ok=1", status_code=302)


@app.get("/withdraws", response_class=HTMLResponse)
async def withdraws_page(request: Request, _: bool = Depends(require_login)):
    withdraws = await db.get_pending_withdraws()
    return templates.TemplateResponse("withdraws.html", {
        "request": request,
        "withdraws": withdraws,
        "page": "withdraws"
    })


@app.post("/withdraws/{wid}/paid")
async def wd_paid_web(request: Request, wid: int, _: bool = Depends(require_login)):
    await db.claim_withdraw(wid, "paid")
    return RedirectResponse("/withdraws", status_code=302)


@app.post("/withdraws/{wid}/reject")
async def wd_reject_web(request: Request, wid: int, _: bool = Depends(require_login)):
    claimed = await db.claim_withdraw(wid, "rejected")
    if claimed:
        withdraw = await db.get_withdraw(wid)
        if withdraw:
            await db.refund_balance(withdraw["user_id"], withdraw["amount"])
    return RedirectResponse("/withdraws", status_code=302)


@app.get("/ads", response_class=HTMLResponse)
async def ads_page(request: Request, _: bool = Depends(require_login)):
    ads = await db.get_all_ads()
    return templates.TemplateResponse("ads.html", {
        "request": request,
        "ads": ads,
        "page": "ads"
    })


@app.post("/ads/delete/{key}")
async def ad_delete(request: Request, key: str, _: bool = Depends(require_login)):
    await db.delete_ad(key)
    return RedirectResponse("/ads", status_code=302)


@app.get("/broadcast", response_class=HTMLResponse)
async def broadcast_page(request: Request, _: bool = Depends(require_login)):
    return templates.TemplateResponse("broadcast.html", {
        "request": request,
        "page": "broadcast",
        "result": None
    })


@app.post("/broadcast")
async def broadcast_send(request: Request, text: str = Form(...), _: bool = Depends(require_login)):
    if not text.strip():
        return templates.TemplateResponse("broadcast.html", {
            "request": request,
            "page": "broadcast",
            "result": "❌ Xabar matni bo'sh bo'lishi mumkin emas."
        })

    if bot is None:
        return templates.TemplateResponse("broadcast.html", {
            "request": request,
            "page": "broadcast",
            "result": "❌ BOT_TOKEN sozlanmagan, xabar yuborib bo'lmaydi."
        })

    users = await db.get_all_user_ids()
    success = 0
    fail = 0
    for uid in users:
        try:
            await bot.send_message(uid, text, parse_mode="HTML")
            success += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)  # Telegram flood-limitiga tushmaslik uchun

    return templates.TemplateResponse("broadcast.html", {
        "request": request,
        "page": "broadcast",
        "result": f"✅ Yuborildi! Muvaffaqiyatli: {success} | Xato: {fail} (jami {len(users)} foydalanuvchi)"
    })


@app.get("/api/stats")
async def api_stats(request: Request, _: bool = Depends(require_login)):
    stats = await db.get_stats()
    return JSONResponse(dict(stats))
