"""A community node's feeds: the names, the fixed words, and the subscriber store.

A subscriber is a chat id, the feeds picked and a language, nothing else. The id lives in the `subscribers` table
only: it is not logged, not put in a URL, and `backup.sh` leaves the table's data out.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

import packs
import placepdf
import placewords
import settings
import water

log = logging.getLogger("planetai")
STALE = timedelta(hours=12)   # a held line older than this is dropped, never sent late
_sleep = time.sleep

LANGS = ("en", "id")
# The six feeds every community node has, in the order the page shows them. `after` in a pack's feed names one of
# these (or another pack's feed) and the pack's feed goes right behind it; with no match it goes before `waves`.
# What a feed sends is in `about` and `when`; the words are the node's, so a pack's feed words are its own.
_CORE = [
    {"name": "weekly", "icon": "📋", "group": "week",
     "en": {"label": "Weekly report",
            "about": "The week here in a few lines: the worst air, the hottest afternoon, the highest swell, the rain.",
            "when": "Mondays at 07:00"},
     "id": {"label": "Laporan mingguan",
            "about": "Seminggu di sini dalam beberapa baris: udara terburuk, sore terpanas, ombak tertinggi, hujan.",
            "when": "Senin pukul 07.00"}},
    {"name": "air", "icon": "🌫️", "group": "event",
     "en": {"label": "Air", "about": "When the air around here turns unhealthy, or smoke arrives.",
            "when": "Once a day at most"},
     "id": {"label": "Udara", "about": "Saat udara di sekitar sini menjadi tidak sehat, atau asap datang.",
            "when": "Paling banyak sekali sehari"}},
    {"name": "heat", "icon": "🌡️", "group": "event",
     "en": {"label": "Heat", "about": "When tomorrow will feel hotter than usual.", "when": "The evening before"},
     "id": {"label": "Panas", "about": "Saat besok akan terasa lebih panas dari biasanya.",
            "when": "Malam sebelumnya"}},
    {"name": "waves", "icon": "🌊", "group": "event",
     "en": {"label": "Big swell warning",
            "about": "A heavy, long-period swell is coming. Sheltered beaches only, small boats stay in.",
            "when": "When it happens"},
     "id": {"label": "Peringatan ombak besar",
            "about": "Ombak besar berperiode panjang akan datang: hanya pantai yang terlindung, perahu kecil tetap di darat.",
            "when": "Saat itu terjadi"}},
    {"name": "fire", "icon": "🔥", "group": "event",
     "en": {"label": "Fire", "about": "Fire seen by satellite near here, or upwind.", "when": "Any time, even at night"},
     "id": {"label": "Api", "about": "Api terlihat satelit di dekat sini, atau di arah datangnya angin.",
            "when": "Kapan saja, juga malam hari"}},
    {"name": "rain", "icon": "🌧️", "group": "event",
     "en": {"label": "Rain and floods", "about": "Heavy rain in the next 24 hours.",
            "when": "Once a day at most, and once before a storm"},
     "id": {"label": "Hujan dan banjir", "about": "Hujan lebat dalam 24 jam ke depan.",
            "when": "Paling banyak sekali sehari, dan sekali sebelum hujan lebat"}},
]
_CORE_NAMES = [f["name"] for f in _CORE]
_RESERVED = ("lang",)   # a button's `lang:<code>` is the language, so no feed goes by that name
_WARNED: set = set()   # a left-out pack feed is said once, not on every read of the catalogue
URGENT = {"fire": {"fire/fire_upwind_near"}, "air": {"fire/smoke_local_arriving"}}   # rules that skip the one-line-a-day cap, by feed
OVER_CAP = {"rain": {"terrain/water_before_storm"}}   # rules that skip the cap check but are held in quiet hours


def _warn(*key) -> None:
    if key not in _WARNED:
        _WARNED.add(key)
        log.warning(key[0], *key[1:])


def _pack_feeds() -> list[dict]:
    """The feeds the enabled packs declare in `pack.yaml` (`feeds:`), as {name, icon, after, en, id}. A feed with no
    name, no icon or no English label, about and when, or one named like a core feed or an earlier pack feed, is left
    out with a warning. A missing Indonesian word reads as the English one."""
    out: list[dict] = []
    for m in packs.manifests():
        pid = str(m.get("id"))
        block = m.get("feeds")
        if block is not None and not isinstance(block, list):
            _warn("pack %s: `feeds:` is not a list and is left out", pid)
            continue
        for raw in block or []:
            ok = isinstance(raw, dict) and isinstance(raw.get("name"), str) and raw["name"] and raw.get("icon")
            en = raw.get("en") if ok and isinstance(raw.get("en"), dict) else {}
            if not ok or not all(en.get(k) for k in ("label", "about", "when")):
                _warn("pack %s: a feed is left out (needs name, icon, and en label, about, when)", pid)
                continue
            if ":" in raw["name"] or len(raw["name"].encode()) > 40:   # `fd:<name>:<lang>` must fit Telegram's 64 bytes
                _warn("pack %s: feed %s is left out (the name has a colon or is over 40 bytes)", pid, raw["name"][:40])
                continue
            if raw["name"] in _CORE_NAMES or raw["name"] in _RESERVED or any(raw["name"] == f["name"] for f in out):
                _warn("pack %s: feed %s is left out (the name is taken)", pid, raw["name"])
                continue
            idn = raw.get("id") if isinstance(raw.get("id"), dict) else {}
            out.append({"name": raw["name"], "icon": str(raw["icon"]), "after": raw.get("after"), "group": "event",
                        "en": {k: str(en[k]) for k in ("label", "about", "when")},
                        "id": {k: str(idn.get(k) or en[k]) for k in ("label", "about", "when")}})
    return out


def _ordered() -> list[dict]:
    order = [dict(f) for f in _CORE]
    for f in _pack_feeds():
        at = next((i + 1 for i, g in enumerate(order) if g["name"] == f["after"]), None)
        if at is None:
            at = next(i for i, g in enumerate(order) if g["name"] == "waves")
        order.insert(at, f)
    return order


def catalogue(lang: str = "en") -> list[dict]:
    """Every feed this node offers, in order: {name, label, about, when, icon, group}. `group` is "week" for the
    weekly report and "event" for the rest. Packs that are turned off declare nothing, so their feeds are not here."""
    lang = lang if lang in LANGS else "en"
    return [{"name": f["name"], "label": f[lang]["label"], "about": f[lang]["about"], "when": f[lang]["when"],
             "icon": f["icon"], "group": f["group"]} for f in _ordered()]


def names() -> list[str]:
    return [f["name"] for f in _ordered()]


WORDS = {
    "en": {
        "title": "{place} community node",
        "pick": "Pick what you want to get. /feeds changes it any time.",
        "keeps": "This node keeps only your chat number and what you picked. /stop deletes it.",
        "other": "I send what you picked here. /feeds changes it, /stop ends it.",
        "stopped": "Done. This node no longer keeps your chat. /start to come back.",
        "nothing_now": "Nothing new today for {feeds}.",
        "no_week": "The first weekly message comes on Monday at 07:00.",
    },
    "id": {
        "title": "Node komunitas {place}",
        "pick": "Pilih yang ingin kamu terima. /feeds untuk mengubahnya kapan saja.",
        "keeps": "Node ini hanya menyimpan nomor chat kamu dan pilihanmu. /stop menghapusnya.",
        "other": "Saya mengirim yang kamu pilih di sini. /feeds untuk mengubah, /stop untuk berhenti.",
        "stopped": "Selesai. Node ini tidak lagi menyimpan chat kamu. /start untuk kembali.",
        "nothing_now": "Belum ada kabar hari ini untuk {feeds}.",
        "no_week": "Pesan mingguan pertama datang Senin pukul 07.00.",
    },
}


def place() -> str:
    return settings.get("PLACE_NAME", "").strip() or os.getenv("NODE_NAME", "").strip() or "node"


def _row(cur, chat: str):
    cur.execute("SELECT feeds, lang FROM subscribers WHERE chat_id = %s", (chat,))
    return cur.fetchone()


def _build(lang: str, picked: list[str], carry: bool = False) -> dict:
    """The card. `carry` puts the language in each feed button (`fd:<name>:<lang>`): a chat with no row has nowhere
    else to keep the language it chose, and its first pick must not lose it."""
    w = WORDS[lang]
    tail = ":" + lang if carry and lang != "en" else ""
    btn = [{"text": ("✓ " if f["name"] in picked else "") + f["label"], "callback_data": "fd:" + f["name"] + tail}
           for f in catalogue(lang)]
    langs = [{"text": ("✓ " if lang == code else "") + label, "callback_data": "fl:" + code}
             for code, label in (("en", "English"), ("id", "Bahasa Indonesia"))]
    return {"text": f"{w['title'].format(place=place())}\n{w['pick']}\n\n{w['keeps']}",
            "keyboard": [btn[:4], btn[4:], langs], "lang": lang, "other": w["other"], "name": place()}


def card(cur, chat: str) -> dict | None:
    """The subscribe card for this chat, or None when it is not a subscriber."""
    row = _row(cur, chat)
    return _build(row["lang"], row["feeds"]) if row else None


def blank_card(lang: str = "en") -> dict:
    """The card with no feed ticked: what a chat sees before it has picked a feed. It keeps nothing, so a language
    other than English rides in the feed buttons (`fd:<name>:<lang>`) and `toggle` reads it back on the first pick."""
    return _build(lang if lang in LANGS else "en", [], carry=True)


def start(cur, chat: str) -> dict:
    """The card for a subscriber, else the blank one. Looking at the card never makes a row."""
    return card(cur, chat) or blank_card()


def save(cur, chat: str, picks: list[str], lang: str) -> list[str] | None:
    """Store the picks this node offers (in catalogue order; a name it does not offer is dropped), making the row if
    there is none. With no known pick the row is deleted and this returns None. A `lang` that is not one of LANGS
    keeps the row's language, or English."""
    want = set(picks)
    known = [n for n in names() if n in want]
    if not known:
        stop(cur, chat)
        return None
    if lang not in LANGS:
        row = _row(cur, chat)
        lang = row["lang"] if row else "en"
    cur.execute("INSERT INTO subscribers (chat_id, feeds, lang) VALUES (%s, %s, %s) "
                "ON CONFLICT (chat_id) DO UPDATE SET feeds = EXCLUDED.feeds, lang = EXCLUDED.lang",
                (chat, known, lang))
    return known


def toggle(cur, chat: str, what: str) -> dict:
    """Flip a feed or set the language; anything else leaves the row as it is. With no row, a feed makes it with that
    feed alone, and a language makes nothing (it is only the blank card in that language)."""
    row = _row(cur, chat)
    name, _, code = what.partition(":")          # a feed's button is `<name>`, or `<name>:<lang>` from a blank card
    pick = name if name in names() and name not in _RESERVED and ":" not in code else None
    if not row:
        if pick:
            save(cur, chat, [pick], code if code in LANGS else "en")
            return card(cur, chat)
        return blank_card(what[5:] if what.startswith("lang:") else "en")
    feeds, lang = list(row["feeds"]), row["lang"]
    if what.startswith("lang:") and what[5:] in LANGS:
        lang = what[5:]
    elif pick:
        feeds = [n for n in names() if (n in feeds) != (n == pick)]
    else:
        return card(cur, chat)
    if not feeds:                         # the last pick unticked: nobody is subscribed to nothing
        stop(cur, chat)
        return blank_card(lang)
    cur.execute("UPDATE subscribers SET feeds = %s, lang = %s WHERE chat_id = %s", (feeds, lang, chat))
    return card(cur, chat)


def stop(cur, chat: str) -> bool:
    cur.execute("DELETE FROM subscribers WHERE chat_id = %s", (chat,))
    gone = cur.rowcount > 0
    water.forget(cur, chat)       # what this chat answered stays, unlinked from the chat
    return gone


def counts(cur) -> dict:
    cur.execute("SELECT feeds FROM subscribers")
    rows = cur.fetchall()
    return {"total": len(rows), "feeds": {n: sum(n in r["feeds"] for r in rows) for n in names()}}


def allowed(cur, sensor_id: str, metric: str | None) -> bool:
    """May a reading of this sensor reach a subscriber: the node's own (`node` or none), or a sensor that is outdoors
    and, for `metric`, not marked private. Same predicate as packs.public_sql. An unknown sensor is not allowed."""
    if sensor_id in ("", "node", None):
        return True
    cur.execute(f"SELECT s.indoor, {packs.public_sql('m')} AS pub FROM sensors s "
                "CROSS JOIN LATERAL (SELECT s.sensor_id AS sensor_id, %s::text AS metric) m WHERE s.sensor_id = %s",
                (metric, sensor_id))
    row = cur.fetchone()
    return bool(row) and not row["indoor"] and bool(row["pub"])


class _Blank(str):
    """A column that came back NULL, said as a dash whatever the placeholder's format asks: `{n:.0f}` on a plain
    "—" raises, and the caller's fallback then sends the template itself, braces and all."""

    def __format__(self, spec):
        return str(self)


BLANK = _Blank("—")


def _fill(tmpl: str, row: dict) -> str:
    return tmpl.format(**{k: (BLANK if v is None else v) for k, v in row.items()})


def _plain(v):
    """JSON has no NaN or infinity, and Jsonb refuses them: they become null."""
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if isinstance(v, list):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    return v


def _data(block: dict, row: dict):
    """What the feed block's `data: <column>` names in the row, as JSON (a string is parsed, a decoded list or dict is
    kept as plain numbers and strings: Postgres hands a numeric back as a Decimal, which Jsonb cannot store), or None
    when there is no such column or its value is not JSON."""
    col = block.get("data")
    got = row.get(col) if isinstance(col, str) else None
    try:
        if isinstance(got, (str, bytes)):
            got = json.loads(got)
        got = json.loads(json.dumps(got, default=float))
    except (TypeError, ValueError, OverflowError, RecursionError):
        return None
    return _plain(got) if isinstance(got, (list, dict)) else None


def enqueue(cur, rule: dict, row: dict, sensor_id: str, now: datetime) -> bool:
    """Queue the rule's feed line (its `feed:` block) for the next send pass. True when a row was queued. One line a
    feed per local day, except for the feed's urgent rules; indoor and private readings never get here."""
    block = rule.get("feed")
    feed = next((f for f in catalogue() if block and f["name"] == block.get("name")), None)
    if placewords.is_house() or not feed:
        return False
    metric = block.get("metric") or (rule.get("watch") or {}).get("metric")
    if not allowed(cur, sensor_id, metric):
        return False
    urgent = rule["id"] in URGENT.get(feed["name"], ())
    if not urgent and rule["id"] not in OVER_CAP.get(feed["name"], ()):
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        cur.execute("SELECT 1 FROM feed_queue WHERE feed = %s AND ts >= %s AND rule_id IS DISTINCT FROM 'water/ask' LIMIT 1",
                    (feed["name"], midnight))
        if cur.fetchone():
            return False
    try:
        en = _fill(block["en"], row)
        texts = {"en": en, "id": _fill(block["id"], row) if block.get("id") else en}
    except (KeyError, IndexError, ValueError, TypeError):
        return False                      # a line with a hole in it is never sent
    data = _data(block, row)
    if data is not None:
        texts["data"] = data              # beside the words, for the page; `_text` reads the words only
    cur.execute("INSERT INTO feed_queue (feed, rule_id, texts, urgent) VALUES (%s, %s, %s, %s)",
                (feed["name"], rule["id"], Jsonb(texts), urgent))
    return True


def _local_midnight(now: datetime | None = None) -> datetime:
    try:
        now = now or datetime.now(ZoneInfo(os.getenv("NODE_TZ", "").strip() or "UTC"))
    except Exception:  # noqa: BLE001
        now = now or datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _text(texts: dict, lang: str) -> str:
    return texts.get(lang) or texts["en"]


def _default_post(url: str, body: dict):
    import channels  # noqa: PLC0415 — channels pulls in the sources; the pass needs it only to send
    return channels._tg_post(url, body, waits=())


def send_pass(cur, now: datetime, quiet: bool, post=None) -> dict:
    """Turn the open queue lines into one message per subscriber. Lines older than 12 h are dropped; in quiet hours
    only urgent lines go and the rest stay open. 403 deletes the subscriber, 429 waits its retry_after and tries that
    chat once more. No chat id, token or URL is logged."""
    n = {"sent": 0, "held": 0, "dropped": 0, "gone": 0}
    cur.execute("SELECT id, ts, feed, texts, urgent, keyboard FROM feed_queue WHERE done = false ORDER BY ts, id")
    open_ = cur.fetchall()
    fresh = [q for q in open_ if now - q["ts"] <= STALE]
    n["dropped"] = len(open_) - len(fresh)
    go = [q for q in fresh if q["urgent"] or not quiet]
    n["held"] = len(fresh) - len(go)
    tok = ""
    if post is None:
        import channels  # noqa: PLC0415
        tok = channels.TG()[0]
        if not tok and go:
            go = []                       # no bot token: nothing can be sent, so nothing is marked done
            n["held"] = len(fresh)
        post = _default_post
    outage = False
    if go:
        cur.execute("SELECT chat_id, feeds, lang, since FROM subscribers")
        for s in cur.fetchall():
            mine = [q for q in go if q["feed"] in s["feeds"] and q["ts"] > s["since"]]
            if not mine:
                continue
            plain = [q for q in mine if not q.get("keyboard")]
            bodies = [{"chat_id": s["chat_id"], "text": "\n\n".join(_text(q["texts"], s["lang"]) for q in plain)}] if plain else []
            for q in mine:                    # a line with buttons is its own message
                if q.get("keyboard"):
                    rows = q["keyboard"].get(s["lang"]) or q["keyboard"].get("en")
                    bodies.append({"chat_id": s["chat_id"], "text": _text(q["texts"], s["lang"]),
                                   "reply_markup": {"inline_keyboard": rows}})
            url = f"https://api.telegram.org/bot{tok}/sendMessage"
            ok, gone = False, False
            for body in bodies:
                for attempt in (0, 1):
                    try:
                        r = post(url, body)
                        if r.status_code == 429 and attempt == 0:
                            try:
                                wait = float(r.json()["parameters"]["retry_after"])
                            except Exception:  # noqa: BLE001
                                wait = 1.0
                            _sleep(min(wait, 60.0))
                            continue
                        if r.status_code == 403:
                            gone = True
                        elif r.status_code == 200:
                            ok = True
                        else:
                            log.warning("feeds: telegram answered %d", r.status_code)
                            outage = outage or r.status_code >= 500 or r.status_code == 429
                    except Exception as e:  # noqa: BLE001 — httpx puts the URL, and so the token, in its messages
                        log.warning("feeds: a send failed: %s", type(e).__name__)
                        outage = True
                    break
                if gone:
                    break
            if gone:
                stop(cur, s["chat_id"])
                n["gone"] += 1
            elif ok:
                cur.execute("UPDATE subscribers SET last_sent = %s WHERE chat_id = %s", (now, s["chat_id"]))
                n["sent"] += 1
            _sleep(0.04)
    # Nothing got through and something failed like an outage: the lines stay open for the next pass (the 12 h drop bounds them).
    keep = outage and not n["sent"]
    done = [q["id"] for q in open_ if q not in fresh or (q in go and not keep)]
    if done:
        cur.execute("UPDATE feed_queue SET done = true WHERE id = ANY(%s)", (done,))
    log.info("feeds: sent %d, held %d, dropped %d, gone %d", n["sent"], n["held"], n["dropped"], n["gone"])
    return n


def now_text(cur, chat: str, now: datetime | None = None) -> str:
    """What this subscriber's feeds said today (the newest line of each, never the weekly), or the fixed line."""
    row = _row(cur, chat)
    lang = row["lang"] if row else "en"
    midnight = _local_midnight(now)
    out, quiet = [], []
    for f in catalogue(lang):
        if f["name"] == "weekly" or (row and f["name"] not in row["feeds"]):
            continue
        cur.execute("SELECT texts FROM feed_queue WHERE feed = %s AND ts >= %s AND rule_id IS DISTINCT FROM 'water/ask' "
                    "ORDER BY ts DESC LIMIT 1",
                    (f["name"], midnight))
        got = cur.fetchone()
        (out if got else quiet).append(_text(got["texts"], lang) if got else f["label"])
    if quiet:
        out.append(WORDS[lang]["nothing_now"].format(feeds=", ".join(quiet)))
    return "\n\n".join(out)


def week_text(cur, chat: str) -> str:
    """The newest weekly message in this subscriber's language, or the fixed line before the first Monday."""
    row = _row(cur, chat)
    lang = row["lang"] if row else "en"
    cur.execute("SELECT texts FROM feed_queue WHERE feed = %s ORDER BY ts DESC LIMIT 1", ("weekly",))
    got = cur.fetchone()
    return _text(got["texts"], lang) if got else WORDS[lang]["no_week"]


# A feed whose line is about the next day reaches back to the evening before: surf's 17:00 line is tomorrow's windows,
# so after midnight last night's line is today's. Every other feed counts from local midnight.
LOOKBACK = {"surf": timedelta(hours=8)}


def today(cur, chat: str, now: datetime | None = None) -> dict:
    """What this subscriber's feeds said today, and the day's figures, for the page. `lines` is the newest line of each
    picked feed (never the weekly) since local midnight (surf: since the evening before, with the day it is about),
    with its local time and any data it carries; `figures` is tgday's figure of each picked feed that has one; `quiet`
    the picked feeds with neither. `hours` frames the figures' 48 hours and `sources` credits the forecasts they used.
    A chat with no row has nothing picked, so lines, quiet and figures are empty."""
    import tgday  # noqa: PLC0415 — tgday reads feeds' filters
    row = _row(cur, chat)
    midnight = _local_midnight(now)
    picks = [f for f in row["feeds"] if f != "weekly"] if row else []
    try:
        fig = tgday.figures(cur, list(row["feeds"]) if row else [], row["lang"] if row else "en", now)
    except Exception as e:  # noqa: BLE001 — the lines still go; the error's text can carry anything, its type cannot
        log.warning("tg today figures failed: %s", type(e).__name__)
        fig = {"hours": None, "figures": {}, "sources": []}
    figures = {k: v for k, v in (fig.get("figures") or {}).items() if k in picks}
    out = {"date": midnight.date().isoformat(), "lines": [], "quiet": [], "hours": fig.get("hours"),
           "figures": figures, "sources": fig.get("sources") or []}
    if not row:
        return out
    for f in catalogue(row["lang"]):
        if f["name"] not in picks:
            continue
        since = midnight - LOOKBACK.get(f["name"], timedelta(0))
        cur.execute("SELECT ts, texts FROM feed_queue WHERE feed = %s AND ts >= %s AND rule_id IS DISTINCT FROM 'water/ask' "
                    "ORDER BY ts DESC LIMIT 1",
                    (f["name"], since))
        got = cur.fetchone()
        if not got:
            if f["name"] not in figures:
                out["quiet"].append({"feed": f["name"], "icon": f["icon"], "label": f["label"]})
            continue
        ts = got["ts"].astimezone(midnight.tzinfo) if got["ts"].tzinfo else got["ts"]
        said = {"feed": f["name"], "icon": f["icon"], "label": f["label"], "time": ts.strftime("%H:%M"),
                "text": _text(got["texts"], row["lang"]), "data": got["texts"].get("data")}
        if f["name"] in LOOKBACK:   # the day such a line is about: last night's is today's, tonight's is tomorrow's
            said["day"] = "tomorrow" if ts >= midnight else "today"
        out["lines"].append(said)
    return out


def week(cur, chat: str) -> dict:
    """The newest weekly message for the page: the first line is the head, a last line with a link moves to `link`
    (the URL alone), the rest are `lines`, and `bars` are the seven days stored beside the text. Before the first
    Monday it is the fixed line."""
    row = _row(cur, chat)
    lang = row["lang"] if row else "en"
    cur.execute("SELECT ts, texts FROM feed_queue WHERE feed = %s ORDER BY ts DESC LIMIT 1", ("weekly",))
    got = cur.fetchone()
    if not got:
        return {"head": WORDS[lang]["no_week"], "lines": [], "link": None, "bars": []}
    parts = _text(got["texts"], lang).split("\n")
    link = None
    if len(parts) > 1 and (m := re.search(r"https?://\S+", parts[-1])):
        link = m.group(0)
        parts.pop()
        if placepdf.fresh():   # queued on Monday, printed since: open this print's PDF, whatever address was queued
            if (pm := _QUEUED_PAGE.search(link) or _QUEUED_PDF.search(link)):
                link = link[:pm.start()] + _pdf_path()
    data = got["texts"].get("data")
    bars = data.get("bars") if isinstance(data, dict) else None
    if not isinstance(bars, list):   # queued before the bars were stored: read them from the readings, as the job would
        bars = _old_week_bars(cur, got["ts"])
    return {"head": parts[0], "lines": parts[1:], "link": link, "bars": bars}


def _old_week_bars(cur, queued: datetime) -> list[dict]:
    """The seven days the weekly message queued at `queued` is about (the Monday-to-Sunday before its Monday, local
    time), or [] when none of them has a reading."""
    try:
        tz = ZoneInfo(os.getenv("NODE_TZ", "").strip() or "UTC")
    except Exception:  # noqa: BLE001
        tz = timezone.utc
    monday = queued.astimezone(tz).date()
    monday -= timedelta(days=monday.weekday())
    bars = _week_bars(cur, monday - timedelta(days=7), monday)
    return bars if any(b["pm25"] is not None for b in bars) else []


DAYS = {"en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        "id": ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]}
MONTHS = {"en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
          "id": ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]}
WEEK = {
    "en": {"clean": "Air was clean all week; the worst moment was {v} µg/m³ near {name}, {day}.",
           "mostly": "Air was mostly clean; {day} was the worst, {v} µg/m³ near {name}.",
           "bad": "Air was unhealthy on {k} days; {day} was the worst, {v} µg/m³ near {name}.",
           "bad_one": "Air was unhealthy on one day, {day}: {v} µg/m³ near {name}.",
           "heat": "The hottest afternoon was {day}, {v} °C.",
           "sea": "Swell peaked {day}, {v} m.",
           "rain": "{v} mm of rain fell, most on {day}.",
           "rhythm": "Evenings around {v}:00 are when the air is worst here.",
           "link": "The full report: {v}"},
    "id": {"clean": "Udara bersih sepanjang minggu; paling buruk {v} µg/m³ dekat {name}, hari {day}.",
           "mostly": "Udara sebagian besar bersih; paling buruk hari {day}, {v} µg/m³ dekat {name}.",
           "bad": "Udara tidak sehat {k} hari; {day} paling buruk, {v} µg/m³ dekat {name}.",
           "heat": "Siang terpanas hari {day}, {v} °C.",
           "sea": "Ombak tertinggi hari {day}, {v} m.",
           "rain": "Hujan {v} mm, paling banyak hari {day}.",
           "rhythm": "Sekitar pukul {v}.00 udara di sini paling buruk.",
           "link": "Laporan lengkap: {v}"},
}
NEIGHBOUR = {"en": "a neighbour's station", "id": "stasiun tetangga"}   # a child's station is never named
# Outdoor and public rows only: `sensors.indoor` and the channel-role predicate every road out of the house uses. A
# child's station counts only when the child signs its pushes: a signing child sends `indoor` with every row, and an
# older child did not, so its rooms were stored as outdoor (the same condition as air-quality/air_unhealthy_around).
_OUT = ("NOT s.indoor AND (s.kind = 'sensor' OR (s.kind = 'child' AND EXISTS (SELECT 1 FROM children c "
        "WHERE c.node_id IS NOT NULL AND left(s.sensor_id, length(c.name) + 1) = c.name || '/'))) "
        "AND r.mean IS NOT NULL AND r.bucket >= %s AND r.bucket < %s")


def _span(a: date, lang: str) -> str:
    b = a + timedelta(days=6)
    m = MONTHS[lang]
    return f"{a.day}–{b.day} {m[b.month - 1]}" if a.month == b.month else f"{a.day} {m[a.month - 1]}–{b.day} {m[b.month - 1]}"


def _fmt(x: float, dp: int, lang: str = "en") -> str:
    out = f"{x:.{dp}f}"
    return out.replace(".", ",") if lang == "id" else out


def _name(n: str) -> str:
    """A station name without its trailing bracket: "TPA Kutuh (Smart Citizen)" is "TPA Kutuh"."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", n or "")


def _rain(cur, w0: date, w1: date):
    """(mm, busiest day) for the week, or None. The first series that exists wins: an outdoor sensor's `rain` or
    `precipitation`; else the model point's `precipitation` (Open-Meteo, the only rain this node has when no sensor
    reports it); else the stored past hours of `fc_rain`, the mean of the forecast points. Hourly means, summed."""
    for metrics, extra in ((["rain", "precipitation"], "NOT s.indoor AND s.kind = 'sensor'"),
                           (["precipitation"], "true"), (["fc_rain"], "true")):
        cur.execute(
            "WITH h AS (SELECT r.bucket, avg(r.mean) AS mm FROM readings_1h r JOIN sensors s USING (sensor_id) "
            f"WHERE r.metric = ANY(%s) AND {extra} AND r.mean IS NOT NULL AND r.bucket >= %s AND r.bucket < %s "
            f"AND r.bucket < now() AND {packs.public_sql('r')} GROUP BY r.bucket), "
            "d AS (SELECT bucket::date AS day, sum(mm) AS mm FROM h GROUP BY 1) "
            "SELECT (SELECT sum(mm) FROM d) AS mm, (SELECT day FROM d ORDER BY mm DESC LIMIT 1) AS day",
            (metrics, w0, w1))
        row = cur.fetchone()
        if row and row["mm"] is not None:
            return float(row["mm"]), row["day"]
    return None


_REPORT_PDF, _REPORT_PAGE = "/place/report.pdf", "/ui?layout=doors#place/report"   # the report is on the earlier page
_QUEUED_PAGE = re.compile(r"/ui(\?layout=doors)?#place/report$")   # a page link, with or without the page named
_QUEUED_PDF = re.compile(r"/place/report\.pdf(\?v=[0-9]{1,20})?$")   # a PDF link queued with an older print, or none


def _pdf_path() -> str:
    """The PDF's path with the print's version, so a new print is a new address."""
    v = placepdf.version()
    return _REPORT_PDF + (f"?v={v}" if v else "")


def report_link(public_url: str) -> str:
    """The printed PDF when this node has a fresh one, the Place report page when it has not."""
    return public_url.rstrip("/") + (_pdf_path() if placepdf.fresh() else _REPORT_PAGE)


def _week(cur, week_start: date, place_name: str, public_url: str):
    """(texts, n): the weekly message for the Monday-to-Sunday before `week_start`, and how many lines besides the head
    and the link it has. Each line is left out when its rows are missing."""
    w0 = week_start - timedelta(days=7)
    w = (w0, week_start)
    lines: list[dict] = []          # {"key", "v", "day", "name", "k"} per line, in order

    cur.execute(  # the worst day by its median and that day's highest hour; the week's highest hour
        f"WITH h AS (SELECT r.bucket, r.mean, s.name, s.kind = 'child' AS child FROM readings_1h r "
        f"JOIN sensors s USING (sensor_id) WHERE r.metric = 'pm25' AND {_OUT} AND {packs.public_sql('r')}), "
        "d AS (SELECT bucket::date AS day, percentile_cont(0.5) WITHIN GROUP (ORDER BY mean) AS med FROM h GROUP BY 1), "
        "w AS (SELECT day, med FROM d ORDER BY med DESC LIMIT 1), "
        "t AS (SELECT bucket::date AS day, mean, name, child FROM h ORDER BY mean DESC LIMIT 1) "
        "SELECT w.day, w.med, h.name, h.mean, h.child, (SELECT count(*) FROM d WHERE med >= 35.5) AS k, "
        "t.day AS top_day, t.mean AS top, t.name AS top_name, t.child AS top_child "
        "FROM w JOIN h ON h.bucket::date = w.day CROSS JOIN t ORDER BY h.mean DESC LIMIT 1", w)
    a = cur.fetchone()
    if a:
        # the verdict is the days' medians: an unhealthy day names the worst day and its highest hour. With none, the
        # week's highest hour decides between clean and mostly clean, and is the moment the line names.
        if a["k"]:
            lines.append({"key": "bad", "num": (a["mean"], 0), "day": a["day"], "name": a["name"],
                          "child": a["child"], "k": a["k"]})
        else:
            lines.append({"key": "mostly" if a["top"] >= 35.5 else "clean", "num": (a["top"], 0),
                          "day": a["top_day"], "name": a["top_name"], "child": a["top_child"]})

    cur.execute(  # per local hour 12:00-17:59 the median of the sensors' hourly means; the highest of those
        f"SELECT r.bucket::date AS day, percentile_cont(0.5) WITHIN GROUP (ORDER BY r.mean) AS mean "
        f"FROM readings_1h r JOIN sensors s USING (sensor_id) "
        f"WHERE r.metric = 'temp' AND {_OUT} AND extract(hour FROM r.bucket) BETWEEN 12 AND 17 "
        f"AND {packs.public_sql('r')} GROUP BY r.bucket ORDER BY 2 DESC LIMIT 1", w)
    t = cur.fetchone()
    if t:
        lines.append({"key": "heat", "num": (t["mean"], 0), "day": t["day"]})

    cur.execute(  # the sea's model point; public
        f"SELECT r.bucket::date AS day, r.mean FROM readings_1h r JOIN sensors s USING (sensor_id) "
        f"WHERE r.metric = 'swell_height_m' AND r.mean IS NOT NULL AND r.bucket >= %s AND r.bucket < %s "
        f"AND {packs.public_sql('r')} ORDER BY r.mean DESC LIMIT 1", w)
    sea = cur.fetchone()
    if sea:
        lines.append({"key": "sea", "num": (sea["mean"], 1), "day": sea["day"]})

    rain = _rain(cur, *w)
    if rain and rain[0] >= 0.1:
        lines.append({"key": "rain", "num": (rain[0], 1), "day": rain[1]})

    cur.execute(  # the rows the Wall reads: the hour the day's fine dust is usually highest
        "SELECT (numbers->>'high_hour')::int AS hour FROM learnings WHERE kind = 'usual' AND scope = 'place' "
        "AND status = 'holding' AND metric = 'pm25' AND numbers ? 'high_hour' ORDER BY n DESC, key LIMIT 1")
    rh = cur.fetchone()
    if rh and rh["hour"] is not None and rh["hour"] >= 17:   # the line says "evenings"; a morning peak is left out
        lines.append({"key": "rhythm", "v": f"{rh['hour']:02d}"})
    n = len(lines)
    if n and public_url:
        lines.append({"key": "link", "v": report_link(public_url)})

    texts = {}
    for lang in LANGS:
        out = [f"📊 {place_name}, {_span(w0, lang)}."]
        for ln in lines:
            day = DAYS[lang][ln["day"].weekday()] if ln.get("day") else ""
            v = _fmt(*ln["num"], lang) if "num" in ln else ln["v"]
            name = NEIGHBOUR[lang] if ln.get("child") else _name(ln.get("name"))
            # one day is its own sentence where the language counts differently ("on 1 days")
            tmpl = (ln.get("k") == 1 and WEEK[lang].get(ln["key"] + "_one")) or WEEK[lang][ln["key"]]
            out.append(tmpl.format(v=v, day=day, name=name, k=ln.get("k")))
        texts[lang] = "\n".join(out)
    return texts, n


def _week_bars(cur, w0: date, w1: date) -> list[dict]:
    """Seven {"day", "pm25"} for the Monday-to-Sunday span from `w0` to `w1`: the day's median of the outdoor, public
    hourly means (the filters `_week` reads), or None for a day with no rows."""
    cur.execute(
        "SELECT r.bucket::date AS day, percentile_cont(0.5) WITHIN GROUP (ORDER BY r.mean) AS pm25 "
        f"FROM readings_1h r JOIN sensors s USING (sensor_id) WHERE r.metric = 'pm25' AND {_OUT} "
        f"AND {packs.public_sql('r')} GROUP BY 1", (w0, w1))
    got = {r["day"]: r["pm25"] for r in cur.fetchall()}
    days = [w0 + timedelta(days=i) for i in range(7)]
    return [{"day": d.isoformat(), "pm25": float(got[d]) if got.get(d) is not None else None} for d in days]


def weekly_texts(cur, week_start: date, place: str, public_url: str) -> dict:  # noqa: A002
    """{"en","id"}: the head line, then the lines this week's rows support, then the link when `public_url` is set."""
    return _week(cur, week_start, place, public_url)[0]


def weekly_job(cur, now: datetime) -> bool:
    """On Monday from 07:00 local, queue the weekly message once: True when it did. Already queued this week is read
    from feed_queue (a 'weekly' row at or after this Monday 07:00). A week with no data lines queues nothing."""
    start = now.replace(hour=7, minute=0, second=0, microsecond=0)
    if now.weekday() != 0 or now < start:
        return False
    cur.execute("SELECT 1 FROM feed_queue WHERE feed = %s AND ts >= %s LIMIT 1", ("weekly", start))
    if cur.fetchone():
        return False
    texts, n = _week(cur, now.date(), place(), settings.get("PUBLIC_URL", ""))
    if not n:
        return False
    texts["data"] = {"bars": _week_bars(cur, now.date() - timedelta(days=7), now.date())}
    cur.execute("INSERT INTO feed_queue (feed, rule_id, texts, urgent) VALUES (%s, %s, %s, %s)",
                ("weekly", None, Jsonb(texts), False))
    return True
