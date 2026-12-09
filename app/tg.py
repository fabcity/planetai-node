"""The community bot's page inside Telegram: GET /tg/ is the page, POST /tg/api/* is what it calls.

These routes are open to the web (the node's share gate lets /tg and /tg/ through), so the only thing that lets a
call in is Telegram's signature on `initData`, checked here on every call. No bearer token opens them, and neither
does the caller being this machine: a public link through Tailscale Funnel reaches the app from the node itself.

The chat is the signed user's own id. It travels in a header and a body, never a URL, and no log line carries it.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import time
import urllib.parse
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse

import feeds
import placewords
import settings

log = logging.getLogger("planetai")

MAX_AGE = 86400                       # seconds: an initData older than a day is refused
SKEW = 300                            # and one dated more than five minutes ahead of this clock
_HEX64 = re.compile(r"[0-9a-f]{64}")  # what Telegram sends as `hash`: a lowercase hex SHA-256
HEADER = "x-telegram-init-data"
PAGE = Path(__file__).resolve().parent / "static" / "tg" / "index.html"


def verify(init_data: str, token: str, now: float) -> dict | None:
    """The fields of `init_data` (with `user` parsed to a dict) when Telegram's signature is good and `auth_date` is at
    most a day old, else None. Telegram's check: drop `hash`, sort the other keys, join `key=value` with newlines, and
    compare the HMAC-SHA256 of that, keyed by HMAC-SHA256("WebAppData", bot token), with `hash`."""
    if not init_data or not token:
        return None
    items = urllib.parse.parse_qsl(init_data, keep_blank_values=True)
    pairs = dict(items)
    if len(pairs) != len(items):            # a key twice (`hash` included) is a string Telegram never signs
        return None
    got = pairs.pop("hash", "")
    if not _HEX64.fullmatch(got):           # before any compare: a non-ASCII hash would make compare_digest raise
        return None
    check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(hmac.new(secret, check.encode(), hashlib.sha256).hexdigest(), got):
        return None
    try:
        age = now - int(pairs["auth_date"])
        if age > MAX_AGE or age < -SKEW:
            return None
        if "user" in pairs:
            pairs["user"] = json.loads(pairs["user"])
    except (KeyError, ValueError, RecursionError):
        return None
    return pairs


def _no(code: int, why: str) -> JSONResponse:
    return JSONResponse({"error": why}, status_code=code)


def _gate(request: Request):
    """(chat, user, None) for a good call, else (None, None, the refusal). In this order: a private node 409, no bot
    token 503, a bad or stale signature 401, a chat that is not the person's own 403."""
    if placewords.is_house():
        return None, None, _no(409, "This is a private node, so it has no community page.")
    token = settings.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        return None, None, _no(503, "This node has no Telegram bot token set, so it cannot tell who is asking.")
    got = verify(request.headers.get(HEADER, ""), token, time.time())
    user = got.get("user") if got else None
    uid = user.get("id") if isinstance(user, dict) else None
    if not got or isinstance(uid, bool) or not isinstance(uid, int):
        return None, None, _no(401, "Open this page from the bot in Telegram.")
    if "chat" in got or got.get("chat_type", "private") not in ("sender", "private"):
        return None, None, _no(403, "This page works only in your own chat with the bot.")
    return str(uid), user, None


def _db():
    from db import db  # noqa: PLC0415 — db.py needs DATABASE_URL at import
    return db()


def _work(route: str, fn):
    """Run fn(cursor); a failure answers 500 and logs the exception's type alone (its text can carry the chat)."""
    try:
        with _db() as con, con.cursor() as cur:
            return fn(cur)
    except Exception as e:  # noqa: BLE001
        log.warning("tg %s failed: %s", route, type(e).__name__)
        return _no(500, "The node could not answer that. Try again in a moment.")


def _me(cur, chat: str, user: dict, hint: str = "", picks=...) -> dict:
    row = feeds._row(cur, chat)
    code = str(user.get("language_code") or "")
    if row:
        lang = row["lang"]
    elif hint in feeds.LANGS:
        lang = hint
    else:
        lang = "id" if code.startswith("id") else "en"
    return {"place": feeds.place(), "lang": lang, "picks": (list(row["feeds"]) if row else None) if picks is ... else picks,
            "catalogue": feeds.catalogue(lang), "public_url": settings.get("PUBLIC_URL", "")}


# What these routes return rests on feeds' own outdoor and public predicates, and on nothing the middleware does: a
# call arriving through Tailscale Funnel reaches the app from the node itself, so it counts as a local caller and skips the
# middleware's indoor scrub (`_drop_indoor`, `_unhoused`) in app/main.py. Do not count on it as a backstop.
router = APIRouter(prefix="/tg")


@router.get("/")
@router.get("", include_in_schema=False)
def page():
    """The page. no-cache, must-revalidate: a phone that keeps the old one after an update is the bug."""
    if placewords.is_house() or not PAGE.exists():
        raise HTTPException(404, "no such page")
    return FileResponse(PAGE, media_type="text/html", headers={"Cache-Control": "no-cache, must-revalidate"})


@router.get("/report", include_in_schema=False)
def report_page():
    """The page the week button opens for the Place report PDF: it shows the download while it comes, then opens the
    file. Same rules as the page: no-cache, and no page at all on a house node."""
    html = PAGE.with_name("report.html")
    if placewords.is_house() or not html.exists():
        raise HTTPException(404, "no such page")
    return FileResponse(html, media_type="text/html", headers={"Cache-Control": "no-cache, must-revalidate"})


@router.get("/tg.js", include_in_schema=False)
def script():
    """The page's one script. It lives in app/static/tg/ but is served here, under /tg/, because the node's /static/
    route takes one flat name and /tg/ is the prefix the share gate and the Funnel mount already open."""
    js = PAGE.with_name("tg.js")
    if placewords.is_house() or not js.exists():
        raise HTTPException(404, "no such page")
    return FileResponse(js, media_type="text/javascript", headers={"Cache-Control": "no-cache, must-revalidate"})


@router.post("/api/me")
async def me(request: Request):
    """Who is asking and what this node offers. An optional body {"lang": "en" or "id"} is the language a chat with no
    row has just chosen on the page: it sets the words of the catalogue. A chat with a row keeps its saved language
    (the page changes that by a save), and a body that is not that is ignored."""
    chat, user, no = _gate(request)
    if no:
        return no
    try:
        body = await request.json()
    except ValueError:                    # not JSON, not UTF-8, or empty
        body = None
    hint = body.get("lang") if isinstance(body, dict) else None
    hint = hint if isinstance(hint, str) else ""
    return await run_in_threadpool(_work, "me", lambda cur: _me(cur, chat, user, hint))


@router.post("/api/save")
async def save(request: Request):
    chat, user, no = _gate(request)
    if no:
        return no
    try:
        body = await request.json()
    except ValueError:
        body = None
    picks = body.get("feeds") if isinstance(body, dict) else None
    if not (isinstance(picks, list) and len(picks) <= 64 and all(isinstance(p, str) and len(p) <= 64 for p in picks)):
        return _no(400, "Send {\"feeds\": [names], \"lang\": \"en\" or \"id\"}.")
    lang = body.get("lang")
    lang = lang if isinstance(lang, str) else ""

    def go(cur):
        kept = feeds.save(cur, chat, picks, lang)
        out = _me(cur, chat, user, lang, picks=kept)
        if kept is None:
            out["stopped"] = True
        return out
    return await run_in_threadpool(_work, "save", go)


@router.post("/api/today")
def today(request: Request):
    chat, _user, no = _gate(request)
    return no or _work("today", lambda cur: feeds.today(cur, chat))


@router.post("/api/week")
def week(request: Request):
    chat, _user, no = _gate(request)
    return no or _work("week", lambda cur: feeds.week(cur, chat))
