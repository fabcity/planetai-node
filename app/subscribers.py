"""The community bot's subscriber routes, called by the agent container. Admin token only, community node only.

Every chat id travels in a POST body, never in a path or query string, so no access log carries one.
"""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import feeds
import placewords
import water
from auth import _admin


class Body(BaseModel):
    chat: str = Field(min_length=1, max_length=64)
    what: str = ""


class AnswerBody(BaseModel):
    chat: str = Field(min_length=1, max_length=64)
    data: str = Field(min_length=1, max_length=64)


def _gate(authorization: str):
    """Admin only; on a private node a 409 response to return, otherwise None."""
    _admin(authorization)
    if placewords.is_house():
        return JSONResponse({"error": placewords.NO_ACT}, status_code=409)


def _db():
    from db import db  # noqa: PLC0415 — db.py needs DATABASE_URL at import
    return db()


router = APIRouter(prefix="/subscribers")


@router.post("/start")
def start(b: Body, authorization: str = Header(default="")):
    if (no := _gate(authorization)):
        return no
    with _db() as con, con.cursor() as cur:
        return feeds.start(cur, b.chat)


@router.post("/toggle")
def toggle(b: Body, authorization: str = Header(default="")):
    if (no := _gate(authorization)):
        return no
    with _db() as con, con.cursor() as cur:
        return feeds.toggle(cur, b.chat, b.what)


@router.post("/stop")
def stop(b: Body, authorization: str = Header(default="")):
    if (no := _gate(authorization)):
        return no
    with _db() as con, con.cursor() as cur:
        row = feeds._row(cur, b.chat)
        feeds.stop(cur, b.chat)
    return {"text": feeds.WORDS[row["lang"] if row else "en"]["stopped"]}


@router.post("/card")
def card(b: Body, authorization: str = Header(default="")):
    if (no := _gate(authorization)):
        return no
    with _db() as con, con.cursor() as cur:
        c = feeds.card(cur, b.chat)
    if c is None:
        raise HTTPException(404, "not a subscriber")
    return c


@router.post("/now")
def now(b: Body, authorization: str = Header(default="")):
    if (no := _gate(authorization)):
        return no
    with _db() as con, con.cursor() as cur:
        return {"text": feeds.now_text(cur, b.chat)}


@router.post("/week")
def week(b: Body, authorization: str = Header(default="")):
    if (no := _gate(authorization)):
        return no
    with _db() as con, con.cursor() as cur:
        return {"text": feeds.week_text(cur, b.chat)}


@router.post("/answer")
def answer(b: AnswerBody, authorization: str = Header(default="")):
    """A tap on the rain question: `data` is the button's callback string. The next card, or the closed line; 404 for a
    chat that is not a subscriber (nothing stored) and for a tap that does not parse. No chat id in any reply."""
    if (no := _gate(authorization)):
        return no
    from datetime import datetime  # noqa: PLC0415
    with _db() as con, con.cursor() as cur:
        row = feeds._row(cur, b.chat)
        got = water.tap(cur, b.chat, b.data, row["lang"] if row else "en", datetime.now(water._tz()))
    if got is None:
        raise HTTPException(404, "no such question")
    return got


@router.get("/counts")
def counts(authorization: str = Header(default="")):
    if (no := _gate(authorization)):
        return no
    with _db() as con, con.cursor() as cur:
        got = feeds.counts(cur)
    return {**got, "labels": {f["name"]: f["label"] for f in feeds.catalogue("en")}}   # the keeper's panel reads the bot's names
