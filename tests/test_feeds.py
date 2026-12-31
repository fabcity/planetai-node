"""The subscriber store and its routes.

    PYTHONPATH=app python3 tests/test_feeds.py
"""
import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
os.environ.update(NODE_KIND="community", NODE_NAME="Ungasan", ADMIN_TOKEN="admin-tok",
                  DATABASE_URL="postgresql://unused/never-connected")

import feeds  # noqa: E402
import settings  # noqa: E402

settings._cache = {"at": time.time() + 1e9, "rows": {"SHARE_LEVEL": "open"}}
ROWS = {}
QUEUE = []
CLOCK = [datetime(2026, 11, 27, 9, 0, tzinfo=timezone.utc)]
SENSORS = {"ag-in": (True, set()), "sc-private": (False, {"pm25"}), "firms-fires": (False, set()), "terrain-point": (False, set())}


class _Cur:
    """The store's SQL over a dict: one statement per call, matched by its first words."""
    rowcount = 0
    _out = None

    def __enter__(self): return self
    def __exit__(self, *a): return False
    def cursor(self): return self

    def execute(self, sql, p=()):
        sql = " ".join(sql.split())
        self._out, self.rowcount = [], 0
        if sql.startswith("INSERT INTO subscribers"):
            assert "ON CONFLICT (chat_id) DO UPDATE" in sql, sql      # a double tap cannot race: one upsert, no read first
            ROWS[p[0]] = dict(ROWS.get(p[0], {}), feeds=list(p[1]), lang=p[2])
        elif sql.startswith("SELECT feeds, lang"):
            self._out = [dict(ROWS[p[0]])] if p[0] in ROWS else []
        elif sql.startswith("UPDATE subscribers SET feeds"):
            ROWS[p[2]].update(feeds=list(p[0]), lang=p[1])
        elif sql.startswith("DELETE FROM subscribers"):
            self.rowcount = 1 if ROWS.pop(p[0], None) else 0
        elif sql.startswith("SELECT s.indoor"):
            s = SENSORS.get(p[1])
            self._out = [{"indoor": s[0], "pub": p[0] not in s[1]}] if s else []
        elif sql.startswith("SELECT 1 FROM feed_queue"):
            skip = "rule_id IS DISTINCT FROM 'water/ask'" in sql
            self._out = [{"one": 1}] if any(q["feed"] == p[0] and q["ts"] >= p[1] and not (skip and q["rule_id"] == "water/ask")
                                            for q in QUEUE) else []
        elif sql.startswith("INSERT INTO feed_queue"):
            QUEUE.append({"id": len(QUEUE) + 1, "feed": p[0], "rule_id": p[1], "texts": p[2].obj, "urgent": p[3],
                          "ts": CLOCK[0], "done": False})
        elif sql.startswith("SELECT id, ts, feed"):
            self._out = [dict(q) for q in sorted(QUEUE, key=lambda q: q["ts"]) if not q["done"]]
        elif sql.startswith("SELECT chat_id, feeds"):
            self._out = [dict(chat_id=k, **v) for k, v in ROWS.items()]
        elif sql.startswith("UPDATE feed_queue SET done"):
            for q in QUEUE:
                if q["id"] in p[0]:
                    q["done"] = True
        elif sql.startswith("UPDATE subscribers SET last_sent"):
            ROWS[p[1]]["last_sent"] = p[0]
        elif sql.startswith(("SELECT texts FROM feed_queue", "SELECT ts, texts FROM feed_queue")):
            skip = "rule_id IS DISTINCT FROM 'water/ask'" in sql
            hit = [q for q in sorted(QUEUE, key=lambda q: q["ts"], reverse=True)
                   if q["feed"] == p[0] and (len(p) < 2 or q["ts"] >= p[1]) and not (skip and q["rule_id"] == "water/ask")]
            self._out = [{"ts": hit[0]["ts"], "texts": hit[0]["texts"]}] if hit else []
        elif sql.startswith("SELECT feeds FROM subscribers"):
            self._out = [{"feeds": list(r["feeds"])} for r in ROWS.values()]
        else:
            raise AssertionError(sql)

    def fetchone(self): return self._out[0] if self._out else None
    def fetchall(self): return self._out


cur = _Cur()
c = feeds.start(cur, "777")
assert "777" not in ROWS, "start makes no row"
c = feeds.toggle(cur, "777", "weekly")
assert ROWS["777"] == {"feeds": ["weekly"], "lang": "en"}
assert c["text"].startswith("Ungasan community node") and "/stop deletes it" in c["text"], c["text"]
assert ["✓ Weekly report", "Air", "Heat", "Big swell warning"] == [b["text"] for b in c["keyboard"][0]]
assert [b["text"] for b in c["keyboard"][1]] == ["Fire", "Rain and floods"]
assert [b["callback_data"] for b in c["keyboard"][-1]] == ["fl:en", "fl:id"]
assert c["keyboard"][0][1]["callback_data"] == "fd:air"
assert ROWS["777"]["feeds"] == ["weekly"] and ROWS["777"]["lang"] == "en"
feeds.toggle(cur, "777", "waves"); feeds.toggle(cur, "777", "weekly")
assert ROWS["777"]["feeds"] == ["waves"]
assert feeds.toggle(cur, "777", "lang:id")["text"].startswith("Node komunitas Ungasan")
assert feeds.stop(cur, "777") and "777" not in ROWS and not feeds.stop(cur, "777")
assert feeds.card(cur, "777") is None
assert feeds.start(cur, "777") and "777" not in ROWS   # back after /stop: nothing kept until a pick
feeds.toggle(cur, "777", "weekly")
assert ROWS["777"]["feeds"] == ["weekly"]               # the first pick makes a fresh row
before = dict(ROWS["777"])
feeds.toggle(cur, "777", "nonsense"); feeds.toggle(cur, "777", "lang:xx")   # unknown: unchanged, no error
assert ROWS["777"] == before
assert feeds.counts(cur) == {"total": 1, "feeds": {"weekly": 1, "air": 0, "heat": 0, "waves": 0, "fire": 0, "rain": 0}}
assert feeds.names() == ["weekly", "air", "heat", "waves", "fire", "rain"]
for k in feeds.WORDS["en"]:
    assert k in feeds.WORDS["id"]
print("ok  feeds store")

# nobody is subscribed before a pick: a chat that has picked nothing has no row
c = feeds.start(cur, "c1")
assert "c1" not in ROWS, "start makes no row"
assert not any("✓" in b["text"] for row in c["keyboard"][:-1] for b in row), c["keyboard"]   # no feed ticked (the last row is the language)
assert c == feeds.blank_card() and c["lang"] == "en"
assert feeds.card(cur, "c1") is None
assert c["name"] == feeds.place() and feeds.blank_card("id")["name"] == feeds.place(), "the bot's hello line names the place"
feeds.toggle(cur, "c1", "air")
assert ROWS["c1"]["feeds"] == ["air"], ROWS                              # the first feed tap makes the row, with that feed only
assert feeds.start(cur, "c1")["keyboard"][0][1]["text"] == "✓ Air"      # a subscriber gets the ticked card
assert feeds.start(cur, "c1")["name"] == feeds.place() and feeds.card(cur, "c1")["name"] == feeds.place()
c = feeds.toggle(cur, "c2", "lang:id")
assert "c2" not in ROWS and c["text"].startswith("Node komunitas Ungasan"), c   # a language tap alone makes nothing
assert c == feeds.blank_card("id") and not any("✓" in b["text"] for row in c["keyboard"][:-1] for b in row)
assert [b["text"] for b in c["keyboard"][-1]] == ["English", "✓ Bahasa Indonesia"]
assert feeds.blank_card("xx") == feeds.blank_card("en")
feeds.toggle(cur, "c1", "lang:id")
c = feeds.toggle(cur, "c1", "air")                                      # unticking the last pick deletes the row
assert "c1" not in ROWS and c == feeds.blank_card("id"), (ROWS, c)
assert feeds.save(cur, "c3", ["rain", "air"], "id") == ["air", "rain"]   # stored in catalogue order
assert ROWS["c3"] == {"feeds": ["air", "rain"], "lang": "id"}, ROWS["c3"]
assert feeds.save(cur, "c3", ["fire"], "xx") == ["fire"] and ROWS["c3"]["lang"] == "id"   # an unknown language keeps the row's
assert feeds.save(cur, "c3", [], "id") is None and "c3" not in ROWS      # no picks: the row goes
assert feeds.save(cur, "c3", [], "id") is None                           # and again with no row: nothing, no error
assert feeds.save(cur, "c4", ["nope"], "en") is None and "c4" not in ROWS   # an unknown name is dropped, not an error
assert feeds.save(cur, "c4", ["nope", "heat", "heat"], "xx") == ["heat"] and ROWS["c4"]["lang"] == "en"
# the language chosen before the first pick rides in the blank card's feed buttons, so the first pick keeps it
bc = feeds.blank_card("id")
assert [b["callback_data"] for b in bc["keyboard"][0]][:2] == ["fd:weekly:id", "fd:air:id"], bc["keyboard"][0]
assert [b["callback_data"] for b in feeds.blank_card()["keyboard"][0]][:2] == ["fd:weekly", "fd:air"]   # English is unchanged
c = feeds.toggle(cur, "c7", bc["keyboard"][0][0]["callback_data"][3:])   # what the bot hands toggle: the data after "fd:"
assert ROWS["c7"] == {"feeds": ["weekly"], "lang": "id"} and c["text"].startswith("Node komunitas Ungasan"), (ROWS["c7"], c["text"])
assert c["keyboard"][0][0]["callback_data"] == "fd:weekly"                 # a card for a subscriber carries no language
c = feeds.toggle(cur, "c8", "air:xx")                                       # a bad language falls back to English
assert ROWS["c8"] == {"feeds": ["air"], "lang": "en"} and c["text"].startswith("Ungasan community node"), ROWS["c8"]
feeds.toggle(cur, "c9", "nope:id"); feeds.toggle(cur, "c9", "air:id:id")    # not a feed of this node: nothing
assert "c9" not in ROWS
# a blank card's button can outlive the row's absence: a chat that has a row by the time it taps `fd:<name>:<lang>`
# still toggles that feed, and the suffix changes neither the row's language nor the feed
ROWS["c10"] = {"feeds": ["weekly"], "lang": "en"}
c = feeds.toggle(cur, "c10", "waves:id")
assert ROWS["c10"] == {"feeds": ["weekly", "waves"], "lang": "en"} and c["lang"] == "en", (ROWS["c10"], c["lang"])
feeds.toggle(cur, "c10", "waves:id")
assert ROWS["c10"] == {"feeds": ["weekly"], "lang": "en"}, ROWS["c10"]
feeds.toggle(cur, "c10", "nope:id"); feeds.toggle(cur, "c10", "air:id:id"); feeds.toggle(cur, "c10", "lang")
assert ROWS["c10"] == {"feeds": ["weekly"], "lang": "en"}, "not a feed of this node: nothing"
feeds.toggle(cur, "c10", "lang:id")
assert ROWS["c10"] == {"feeds": ["weekly"], "lang": "id"}, "the language tap is still the language tap"
for k in ("c1", "c2", "c3", "c4", "c7", "c8", "c10"):
    ROWS.pop(k, None)
print("ok  pick first")

# the feed catalogue: core feeds in a fixed order, feeds a pack declares slotted in, every one with its words
CORE = ["weekly", "air", "heat", "waves", "fire", "rain"]
assert [f["name"] for f in feeds.catalogue()] == CORE and feeds.names() == CORE
for lang in feeds.LANGS:
    for f in feeds.catalogue(lang):
        assert set(f) == {"name", "label", "about", "when", "icon", "group"}, f
        assert all(f[k] for k in ("label", "about", "when", "icon")), (lang, f["name"])
        assert f["group"] in ("week", "event"), f
assert next(f for f in feeds.catalogue() if f["name"] == "waves")["label"] == "Big swell warning"
assert next(f for f in feeds.catalogue("id") if f["name"] == "waves")["label"] == "Peringatan ombak besar"
assert feeds.catalogue("xx") == feeds.catalogue("en")                  # an unknown language reads as English
assert [f["group"] for f in feeds.catalogue()] == ["week"] + ["event"] * 5
assert [f["icon"] for f in feeds.catalogue()] == ["📋", "🌫️", "🌡️", "🌊", "🔥", "🌧️"]
SURF = {"name": "surf", "icon": "🏄", "after": "heat",
        "en": {"label": "Surf", "about": "A good day for the waves.", "when": "Mornings"},
        "id": {"label": "Selancar", "about": "Hari yang bagus untuk ombak.", "when": "Pagi hari"}}
_manifests = feeds.packs.manifests
feeds.packs.manifests = lambda: [{"id": "surf", "feeds": [SURF]}]
try:
    assert feeds.names() == ["weekly", "air", "heat", "surf", "waves", "fire", "rain"], feeds.names()
    assert next(f for f in feeds.catalogue("id") if f["name"] == "surf")["label"] == "Selancar"
    feeds.toggle(cur, "777", "surf")
    assert ROWS["777"]["feeds"] == ["weekly", "surf"], ROWS["777"]
    assert feeds.counts(cur)["feeds"]["surf"] == 1
    assert feeds.save(cur, "c5", ["air", "surf"], "en") == ["air", "surf"]   # a pack's feed is stored while its pack is on
    assert ROWS.pop("c5")["feeds"] == ["air", "surf"]
    feeds.packs.manifests = lambda: [{"id": "x", "feeds": [dict(SURF, after="nowhere")]}]   # no such `after`: before waves
    assert feeds.names() == ["weekly", "air", "heat", "surf", "waves", "fire", "rain"]
    class _Warn(logging.Handler):
        def __init__(self): super().__init__(); self.msgs = []
        def emit(self, rec): self.msgs.append(rec.getMessage())
    _w, _wlog = _Warn(), logging.getLogger("planetai")
    _wlog.addHandler(_w)
    try:
        feeds._WARNED.clear()
        feeds.packs.manifests = lambda: [{"id": "x", "feeds": [dict(SURF, en={"label": "Surf"})]}]   # words missing: left out
        assert feeds.names() == CORE and len(_w.msgs) == 1 and "left out" in _w.msgs[0], _w.msgs
        feeds.packs.manifests = lambda: [{"id": "x", "feeds": [dict(SURF, name="air")]}]   # a core name is ignored, with a warning
        _w.msgs.clear()
        assert feeds.names() == CORE and [f["label"] for f in feeds.catalogue() if f["name"] == "air"] == ["Air"]
        assert len(_w.msgs) == 1 and "air" in _w.msgs[0] and "left out" in _w.msgs[0], _w.msgs   # said once, not per read
        for bad in (5, "surf", {"name": "surf"}):                                   # `feeds:` is not a list
            feeds.packs.manifests = lambda bad=bad: [{"id": "x", "feeds": bad}]
            assert feeds.names() == CORE and len(feeds.catalogue("id")) == 6, bad
        for key in ("en", "id"):                                                       # a string where a dict belongs
            feeds.packs.manifests = lambda key=key: [{"id": "x", "feeds": [dict(SURF, **{key: "Surf"})]}]
            got = feeds.names()
            assert got == (CORE if key == "en" else ["weekly", "air", "heat", "surf", "waves", "fire", "rain"]), (key, got)
        assert next(f for f in feeds.catalogue("id") if f["name"] == "surf")["label"] == "Surf"   # `id:` bad: reads as English
        for bad_name in ("a:b", "s" * 41):                                          # a name that would break a 64-byte callback
            feeds.packs.manifests = lambda bad_name=bad_name: [{"id": "x", "feeds": [dict(SURF, name=bad_name)]}]
            assert feeds.names() == CORE, bad_name
        feeds.packs.manifests = lambda: [{"id": "x", "feeds": [dict(SURF, name="lang")]}]   # `lang:<code>` is the language button
        _n = len(_w.msgs)
        assert feeds.names() == CORE and len(_w.msgs) == _n + 1 and "lang is left out" in _w.msgs[-1], _w.msgs
        feeds.packs.manifests = lambda: [{"id": "x", "feeds": [dict(SURF, name="s" * 40)]}]
        assert "s" * 40 in feeds.names() and len(feeds.blank_card("id")["keyboard"][0][0]["callback_data"].encode()) <= 64
        feeds.packs.manifests = lambda: [{"id": "x", "feeds": ["surf", 5, None, [SURF]]}]   # entries that are not mappings
        assert feeds.names() == CORE
        assert any("not a list" in m for m in _w.msgs), _w.msgs
    finally:
        _wlog.removeHandler(_w)
finally:
    feeds.packs.manifests = _manifests
assert feeds.save(cur, "c6", ["air", "surf"], "en") == ["air"]           # the pack is off: its feed is dropped, not an error
assert ROWS.pop("c6")["feeds"] == ["air"]
ROWS["777"]["feeds"] = ["weekly"]
before = dict(ROWS["777"])
feeds.toggle(cur, "777", "surf")                                         # the pack is off: nothing to flip
assert ROWS["777"] == before, ROWS["777"]
print("ok  feed catalogue")

# the send pass, with 7-digit chat ids so a digit in a count cannot match one in the log
saved_rows, saved_queue = dict(ROWS), list(QUEUE)
T0 = datetime(2026, 11, 27, 9, 0, tzinfo=timezone.utc)
SENT, STATUS, LOGS, SLEPT = [], {}, [], []


class _Resp:
    def __init__(self, code): self.status_code = code
    def json(self): return {"parameters": {"retry_after": 7}}


def fake(url, body):
    chat = body["chat_id"]
    SENT.append((chat, body["text"]))
    return _Resp(STATUS[chat].pop(0) if STATUS.get(chat) else 200)


class _Cap(logging.Handler):
    def emit(self, rec): LOGS.append(rec.getMessage())


logging.disable(logging.NOTSET)
logging.getLogger("planetai").addHandler(_Cap())
logging.getLogger("planetai").setLevel(logging.INFO)
feeds._sleep = SLEPT.append


IDS = iter(range(1000, 9999))


def line(feed, en, urgent=False, ts=T0):
    return {"id": next(IDS), "feed": feed, "rule_id": None, "texts": {"en": en, "id": en + " (id)"},
            "urgent": urgent, "ts": ts, "done": False}


def sub(picked, lang="en"):
    return {"feeds": list(picked), "lang": lang, "since": T0 - timedelta(days=1)}


QUEUE.clear(); ROWS.clear()
QUEUE[:] = [line("air", "Air line"), line("waves", "Waves line"), line("fire", "Fire upwind", urgent=True)]
ROWS.update({"5550001": sub(["air", "waves"]), "5550002": sub(["fire"], lang="id"), "5550003": sub(["weekly"])})
r = feeds.send_pass(cur, T0, quiet=False, post=fake)
assert SENT == [("5550001", "Air line\n\nWaves line"), ("5550002", "Fire upwind (id)")] and r["sent"] == 2, (SENT, r, LOGS)
assert all(q["done"] for q in QUEUE) and ROWS["5550001"]["last_sent"] == T0 and "last_sent" not in ROWS["5550003"]
SENT.clear(); assert feeds.send_pass(cur, T0, quiet=False, post=fake)["sent"] == 0 and SENT == []   # nothing open
# quiet hours hold all but urgent, which goes; the rest goes once after
NIGHT, MORNING = T0.replace(hour=23), T0 + timedelta(hours=7)
QUEUE[:] = [line("air", "Rain", ts=NIGHT), line("fire", "Fire", urgent=True, ts=NIGHT)]
ROWS.update({"5550001": sub(["air", "fire"])}); SENT.clear()
r = feeds.send_pass(cur, NIGHT, quiet=True, post=fake)
assert r["held"] == 1
assert ("5550001", "Fire") in SENT and not QUEUE[0]["done"] and QUEUE[1]["done"]
SENT.clear()
feeds.send_pass(cur, MORNING, quiet=False, post=fake); feeds.send_pass(cur, MORNING, quiet=False, post=fake)
assert [t for _, t in SENT] == ["Rain"], SENT
# a line held past 12 h is dropped, not sent late
QUEUE[:] = [line("air", "Old", ts=T0 - timedelta(hours=13))]; SENT.clear()
r = feeds.send_pass(cur, T0, quiet=False, post=fake)
assert r["dropped"] == 1 and SENT == [] and QUEUE[0]["done"]
# a line queued before someone subscribed does not reach them
QUEUE[:] = [line("air", "Before", ts=T0 - timedelta(days=2))]; SENT.clear()
assert feeds.send_pass(cur, T0 - timedelta(hours=1), quiet=False, post=fake)["sent"] == 0 and SENT == []
# 403 deletes the row, and a new start makes nothing until the chat picks a feed
QUEUE[:] = [line("air", "Air")]; STATUS["5550001"] = [403]; SENT.clear()
r = feeds.send_pass(cur, T0, quiet=False, post=fake)
assert r["gone"] == 1 and "5550001" not in ROWS
feeds.start(cur, "5550001"); assert "5550001" not in ROWS   # /start alone keeps nothing
# 429 waits its retry_after and tries that chat once more
ROWS["5550001"] = sub(["air"]); QUEUE[:] = [line("air", "Air")]; STATUS["5550001"] = [429, 200]; SENT.clear(); SLEPT.clear()
r = feeds.send_pass(cur, T0, quiet=False, post=fake)
assert SENT == [("5550001", "Air")] * 2 and r["sent"] == 1 and 7.0 in SLEPT, (SENT, SLEPT)
# a failure other than 403/429 is logged by type and the pass moves on
def boom(url, body): raise ConnectionError("https://api.telegram.org/botSECRET/sendMessage 5550001")
QUEUE[:] = [line("air", "Air")]; LOGS.clear()
r = feeds.send_pass(cur, T0, quiet=False, post=boom)
assert r["sent"] == 0 and any("ConnectionError" in m for m in LOGS)
assert not any(x in m for m in LOGS for x in ("5550001", "5550002", "5550003", "SECRET")), LOGS
assert any(m == "feeds: sent 0, held 0, dropped 0, gone 0" for m in LOGS)
# an outage (every send raises, or answers 502) keeps the lines open; the next pass sends each once
def down(url, body): raise ConnectionError("down")
def bad(url, body): return _Resp(502)
for failing in (down, bad):
    QUEUE[:] = [line("air", "Air")]; ROWS["5550001"] = sub(["air"]); ROWS["5550002"] = sub(["air"]); SENT.clear()
    assert feeds.send_pass(cur, T0, quiet=False, post=failing)["sent"] == 0 and not QUEUE[0]["done"]
    assert feeds.send_pass(cur, T0, quiet=False, post=fake)["sent"] == 2 and QUEUE[0]["done"]
    assert sorted(c for c, _ in SENT) == ["5550001", "5550002"]
    SENT.clear(); assert feeds.send_pass(cur, T0, quiet=False, post=fake)["sent"] == 0
# one chat 502 and another 200: the lines are done, the 200 subscriber has theirs
def mixed(url, body): return _Resp(502 if body["chat_id"] == "5550001" else 200)
QUEUE[:] = [line("air", "Air")]; LOGS.clear()
r = feeds.send_pass(cur, T0, quiet=False, post=mixed)
assert r["sent"] == 1 and QUEUE[0]["done"] and "feeds: telegram answered 502" in LOGS
# a 400 is logged by its number, never the chat id; a 429 that persists too
def refused(url, body): return _Resp(400)
def slow(url, body): return _Resp(429)
QUEUE[:] = [line("air", "Air")]; LOGS.clear(); SLEPT.clear()
feeds.send_pass(cur, T0, quiet=False, post=refused)
assert "feeds: telegram answered 400" in LOGS and QUEUE[0]["done"]
QUEUE[:] = [line("air", "Air")]; LOGS.clear()
feeds.send_pass(cur, T0, quiet=False, post=slow)
assert "feeds: telegram answered 429" in LOGS and not QUEUE[0]["done"]
assert not any(c in m for m in LOGS for c in ("5550001", "5550002")), LOGS
# a line with buttons goes alone, with reply_markup; plain lines still join
KB = {"en": [[{"text": "Yes", "callback_data": "wa:20261126:y"}]], "id": [[{"text": "Ya", "callback_data": "wa:20261126:y"}]]}
POSTS = []
def keep(url, body): POSTS.append(body); return _Resp(200)
def test_keyboard_line_goes_alone():
    QUEUE[:] = [line("rain", "Rain line"), dict(line("rain", "Did water stand?"), keyboard=KB)]
    ROWS.clear(); ROWS["5550001"] = sub(["rain"]); POSTS.clear()
    assert feeds.send_pass(cur, T0, quiet=False, post=keep)["sent"] == 1
    assert [b["text"] for b in POSTS] == ["Rain line", "Did water stand?"], POSTS
    assert "reply_markup" not in POSTS[0] and POSTS[1]["reply_markup"] == {"inline_keyboard": KB["en"]}, POSTS
    assert all(q["done"] for q in QUEUE)
    ROWS["5550001"]["lang"] = "id"; QUEUE[:] = [dict(line("rain", "Q"), keyboard=KB)]; POSTS.clear()
    feeds.send_pass(cur, T0, quiet=False, post=keep)
    assert POSTS[0]["text"] == "Q (id)" and POSTS[0]["reply_markup"]["inline_keyboard"] == KB["id"], POSTS
def test_plain_lines_still_join():
    QUEUE[:] = [line("air", "Air line"), line("rain", "Rain line")]
    ROWS.clear(); ROWS["5550001"] = sub(["air", "rain"]); POSTS.clear()
    feeds.send_pass(cur, T0, quiet=False, post=keep)
    assert [b["text"] for b in POSTS] == ["Air line\n\nRain line"] and "reply_markup" not in POSTS[0], POSTS
test_keyboard_line_goes_alone(); test_plain_lines_still_join()
# /now and /week
QUEUE[:] = [line("air", "Air today", ts=T0), line("weekly", "Week en", ts=T0 - timedelta(days=3))]
ROWS["5550001"] = sub(["weekly", "air", "heat"], lang="id")
assert feeds.now_text(cur, "5550001", T0) == "Air today (id)\n\n" + feeds.WORDS["id"]["nothing_now"].format(feeds="Panas")
assert feeds.week_text(cur, "5550001") == "Week en (id)"
QUEUE.clear(); ROWS["5550001"]["lang"] = "en"
assert feeds.week_text(cur, "5550001") == feeds.WORDS["en"]["no_week"]
ROWS.clear(); ROWS.update(saved_rows); QUEUE[:] = saved_queue
logging.disable(logging.CRITICAL)
print("ok  send pass")

backup = (ROOT / "backup.sh").read_text()
assert "--exclude-table-data=subscribers" in backup and "--exclude-table-data=feed_queue" in backup
sql = (ROOT / "init.sql").read_text()
assert "CREATE TABLE IF NOT EXISTS subscribers" in sql and "('0.68')" in sql
assert "PLACE_NAME" in settings.RUNTIME and settings.RUNTIME["PLACE_NAME"][0] == "basics"
assert feeds.place() == "Ungasan"
os.environ["NODE_NAME"] = "  "                    # no PLACE_NAME and no NODE_NAME: never a blank at the head
assert feeds.place() == "node"
os.environ["NODE_NAME"] = "Ungasan"
print("ok  schema, backup, setting")

try:
    from fastapi.testclient import TestClient
except ImportError:
    print("feeds: route checks skipped (pip install -r app/requirements.txt)")
    raise SystemExit(0)

import yaml  # noqa: E402

RULES = {}
for f in sorted((ROOT / "packs").glob("*/rules.yml")):
    for r in yaml.safe_load(f.read_text()) or []:
        RULES[f"{f.parent.name}/{r['id']}"] = r
NOW = CLOCK[0]
os.environ["NODE_KIND"] = "community"
r = {"id": "fire/fire_upwind_near", "feed": RULES["fire/fire_upwind_near"]["feed"]}
assert feeds.enqueue(cur, r, {"km": 4, "dir": {"en": "north", "id": "utara"}}, "node", NOW)
assert QUEUE[-1]["texts"]["en"].startswith("\U0001F525 Fire 4 km north") and QUEUE[-1]["urgent"]
assert "di sebelah utara" in QUEUE[-1]["texts"]["id"]
assert feeds.enqueue(cur, r, {"km": 3, "dir": {"en": "north", "id": "utara"}}, "node", NOW)   # urgent: no daily cap
swell = {"id": "coast/heavy_swell", "feed": RULES["coast/heavy_swell"]["feed"]}
assert feeds.enqueue(cur, swell, {}, "node", NOW) and not feeds.enqueue(cur, swell, {}, "node", NOW)   # one a day
# a `water/ask` line is not the day's rain line: it neither blocks it, nor shows in /now or on the page
QUEUE.append({"id": 9001, "feed": "rain", "rule_id": "water/ask", "texts": {"en": "Did water stand?", "id": "Q"},
              "urgent": False, "ts": NOW, "done": False})
ROWS["ask1"] = sub(["rain"])
assert "Did water" not in feeds.now_text(cur, "ask1", NOW) and feeds.today(cur, "ask1", NOW)["lines"] == []
assert feeds.today(cur, "ask1", NOW)["quiet"][0]["feed"] == "rain"
rain = {"id": "forecast/rain_ahead", "feed": {"name": "rain", "en": "Heavy rain ahead", "id": "Hujan lebat", "metric": "rain"}}
assert feeds.enqueue(cur, rain, {}, "node", NOW) and QUEUE[-1]["texts"]["en"] == "Heavy rain ahead"
assert "Heavy rain ahead" in feeds.now_text(cur, "ask1", NOW)
# the storm line follows a rain line queued the same day, and is not urgent; the rain line does not follow it
storm = {"id": "terrain/water_before_storm", "feed": {"name": "rain", "en": "Storm", "id": "Badai", "metric": "rain"}}
assert feeds.enqueue(cur, storm, {}, "node", NOW) and QUEUE[-1]["rule_id"] == "terrain/water_before_storm"
assert QUEUE[-1]["urgent"] is False, "the storm line is held in quiet hours"
assert not feeds.enqueue(cur, rain, {}, "node", NOW), "a second rain line the same day is stopped"
assert not feeds.enqueue(cur, {"id": "x/other", "feed": rain["feed"]}, {}, "node", NOW), "only the named rule skips the cap"
# the loaded rule's own feed block (it names no metric) queues the line with its exact text
real = {"id": "terrain/water_before_storm", "feed": RULES["terrain/water_before_storm"]["feed"]}
assert "metric" not in real["feed"]
assert feeds.enqueue(cur, real, {"sensor_id": "terrain-point", "mm": 41, "days": 3, "m": 300,
                                 "dir": {"en": "south-west", "id": "barat daya"}}, "terrain-point", NOW)
assert QUEUE[-1]["texts"]["en"] == ("\U0001F327\uFE0F 41 mm of rain forecast in the next 24 hours.\n"
                                    "Water stood at the low point 300 m to the south-west on 3 days like this. "
                                    "Worth clearing the drain before it rains."), QUEUE[-1]["texts"]["en"]
ROWS.pop("ask1")
CLOCK[0] = NOW + timedelta(days=1)
assert feeds.enqueue(cur, swell, {}, "node", NOW + timedelta(days=1))                       # past local midnight: again
smoke = {"id": "fire/smoke_arriving", "feed": RULES["fire/smoke_arriving"]["feed"]}
assert smoke["feed"]["metric"] == "pm25"
n = len(QUEUE)
assert not feeds.enqueue(cur, smoke, {"pm25": 80}, "ag-in", NOW), "an indoor sensor never reaches a feed"
assert not feeds.enqueue(cur, smoke, {"pm25": 80}, "sc-private", NOW), "a private metric never does"
assert not feeds.enqueue(cur, smoke, {"pm25": 80}, "nobody-knows", NOW), "an unknown sensor never does"
assert len(QUEUE) == n
assert feeds.enqueue(cur, smoke, {"pm25": 80}, "firms-fires", NOW) and "air outside is 80 µg/m³," in QUEUE[-1]["texts"]["en"]
assert not feeds.enqueue(cur, {"id": "x/y"}, {}, "node", NOW) and not feeds.enqueue(cur, {"id": "x/y", "feed": {"name": "zzz", "en": "a"}}, {}, "node", NOW)
nid = {"id": "x/y", "feed": {"name": "heat", "en": "hot {k}"}}                              # no id template: falls back to en
assert feeds.enqueue(cur, nid, {"k": 1}, "node", NOW) and QUEUE[-1]["texts"] == {"en": "hot 1", "id": "hot 1"}
assert not feeds.enqueue(cur, {"id": "x/z", "feed": {"name": "air", "en": "{missing}"}}, {}, "node", NOW), "a hole in a line"
os.environ["NODE_KIND"] = "home"
n = len(QUEUE)
assert not feeds.enqueue(cur, swell, {}, "node", NOW + timedelta(days=5)), "a private node queues nothing"
assert len(QUEUE) == n
os.environ["NODE_KIND"] = "community"
for rid, rule in RULES.items():
    if "feed" in rule:
        assert rule["feed"]["name"] in feeds.names() and {"en", "id"} <= set(rule["feed"]), rid
        assert all(t.count("\n") <= 1 for t in (rule["feed"]["en"], rule["feed"]["id"])), rid
assert [k for k, v in RULES.items() if "feed" in v] == ["air-quality/air_unhealthy_around", "coast/heavy_swell", "fire/fire_near",
                                                       "fire/fire_upwind_near", "fire/smoke_arriving", "fire/smoke_local_arriving",
                                                       "forecast/rain_ahead", "terrain/water_before_storm"]
print("ok  feed lines")

logging.disable(logging.WARNING)
os.environ.setdefault("PACKS_DIR", str(ROOT / "packs"))
import main  # noqa: E402
import subscribers  # noqa: E402

subscribers._db = lambda: _Cur()
anon = TestClient(main.app)
H = {"Authorization": "Bearer admin-tok"}
assert anon.post("/subscribers/start", json={"chat": "777"}).status_code == 403
assert anon.get("/subscribers/counts").status_code == 403
assert anon.post("/subscribers/start", json={}, headers=H).status_code == 422, "a chat id is required"
assert anon.post("/subscribers/start", json={"chat": ""}, headers=H).status_code == 422
r = anon.post("/subscribers/start", json={"chat": "888"}, headers=H)
assert r.status_code == 200 and r.json()["keyboard"][0][0]["callback_data"] == "fd:weekly", r.text
assert "✓" not in str(r.json()["keyboard"][:-1]) and "888" not in ROWS, "start shows the card and keeps nothing"
assert anon.post("/subscribers/card", json={"chat": "888"}, headers=H).status_code == 404
assert anon.get("/subscribers/counts", headers=H).json()["total"] == 1
_cn = anon.get("/subscribers/counts", headers=H).json()
assert list(_cn["labels"]) == list(_cn["feeds"]) == feeds.names() and _cn["labels"]["waves"] == "Big swell warning", _cn
_manifests_r = feeds.packs.manifests
feeds.packs.manifests = lambda: [{"id": "surf", "feeds": [SURF]}]      # a pack's feed is counted and named by the route
try:
    _cn = anon.get("/subscribers/counts", headers=H).json()
    assert _cn["labels"]["surf"] == "Surf" and "surf" in _cn["feeds"] and list(_cn["labels"]) == feeds.names(), _cn
finally:
    feeds.packs.manifests = _manifests_r
assert anon.post("/subscribers/toggle", json={"chat": "888", "what": "air"}, headers=H).json()["keyboard"][0][1]["text"] == "✓ Air"
assert ROWS["888"]["feeds"] == ["air"] and anon.get("/subscribers/counts", headers=H).json()["total"] == 2
assert anon.post("/subscribers/card", json={"chat": "888"}, headers=H).status_code == 200
assert anon.post("/subscribers/card", json={"chat": "000"}, headers=H).status_code == 404
_midnight = feeds._local_midnight                                                            # "today" is the test's clock, never the wall's
feeds._local_midnight = lambda now=None: _midnight(now or CLOCK[0])
r = anon.post("/subscribers/now", json={"chat": "888"}, headers=H); assert r.status_code == 200, (r.status_code, r.text); assert r.json()["text"].startswith("\U0001F525 Smoke")
assert anon.post("/subscribers/week", json={"chat": "888"}, headers=H).json() == {"text": feeds.WORDS["en"]["no_week"]}
assert anon.post("/subscribers/stop", json={"chat": "888"}, headers=H).json() == {"text": feeds.WORDS["en"]["stopped"]}
assert "888" not in ROWS
# the rain question's tap: admin only, the next card or the closed line, 404 when nothing was stored
_tap = subscribers.water.tap
SEEN = []
subscribers.water.tap = lambda cur, chat, data, lang, now: (SEEN.append((data, lang)), {"text": "Thank you.", "keyboard": None})[1] \
    if data.endswith(":n") else None
try:
    assert anon.post("/subscribers/answer", json={"chat": "888", "data": "wa:20261126:n"}).status_code == 403
    assert anon.post("/subscribers/answer", json={"chat": "888"}, headers=H).status_code == 422
    r = anon.post("/subscribers/answer", json={"chat": "888", "data": "wa:20261126:n"}, headers=H)
    assert r.status_code == 200 and r.json() == {"text": "Thank you.", "keyboard": None} and SEEN == [("wa:20261126:n", "en")], r.text
    assert "888" not in r.text
    assert anon.post("/subscribers/answer", json={"chat": "888", "data": "wa:20261126:y"}, headers=H).status_code == 404
finally:
    subscribers.water.tap = _tap
os.environ["NODE_KIND"] = "home"
r = anon.post("/subscribers/start", json={"chat": "777"}, headers=H)
assert r.status_code == 409 and r.json() == {"error": main.placewords.NO_ACT}, r.text
assert anon.get("/subscribers/counts", headers=H).status_code == 409
assert anon.post("/subscribers/answer", json={"chat": "777", "data": "wa:20261126:n"}, headers=H).status_code == 409
print("ok  feeds routes")

# ---- the weekly message. The SQL is stubbed per line (the fixture week is the one in the spec); a check that the
# air and heat statements read outdoor, public rows only stands in for the indoor sensor at 300 µg/m³.
from datetime import date  # noqa: E402

STUB = {}
SEEN = []


class _Wk(_Cur):
    def execute(self, sql, p=()):
        s = " ".join(sql.split())
        key = ("bars" if "AS pm25" in s else
               "air" if "metric = 'pm25' AND" in s and "WITH h" in s else "heat" if "metric = 'temp'" in s else
               "sea" if "swell_height_m" in s else "rain" if "metric = ANY" in s else
               "rhythm" if "FROM learnings" in s else None)
        if key is None:
            return super().execute(sql, p)
        SEEN.append((key, s, p))
        if key == "bars":   # the day's median of the hourly rows, kept only if the statement filters outdoors as the SQL would
            import statistics
            days = {}
            for h in STUB.get("bars", []):
                if "NOT s.indoor" not in s or not h["indoor"]:
                    days.setdefault(h["day"], []).append(h["mean"])
            self._out = [{"day": d, "pm25": statistics.median(v)} for d, v in sorted(days.items())]
            return
        got = STUB.get(key)
        got = got.get(tuple(p[0])[0], None) if key == "rain" and isinstance(got, dict) else got
        self._out = [got] if got else []


wk = _Wk()
def _air(day, med, name, mean, k, child=False, top=None):
    """The air statement's row: the worst day's highest hour and, by default, the same hour as the week's highest."""
    top = top or {"top_day": day, "top": mean, "top_name": name, "top_child": child}
    return {"day": day, "med": med, "name": name, "mean": mean, "child": child, "k": k, **top}


FIX = {"air": _air(date(2026, 11, 19), 20.0, "Jimbaran", 30.6, 0),
       "heat": {"day": date(2026, 11, 21), "mean": 31.7},
       "sea": {"day": date(2026, 11, 21), "mean": 2.14},
       "rhythm": {"hour": 18}}
STUB.update(FIX)
URL = "https://x.ts.net:8443"
en = feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", URL)["en"]
assert en == ("📊 Ungasan, 17–23 Nov.\n"
              "Air was clean all week; the worst moment was 31 µg/m³ near Jimbaran, Thursday.\n"
              "The hottest afternoon was Saturday, 32 °C.\n"
              "Swell peaked Saturday, 2.1 m.\n"
              "Evenings around 18:00 are when the air is worst here.\n"
              "The full report: https://x.ts.net:8443/ui?layout=doors#place/report"), en
for key, s, p in SEEN:           # outdoor and public only, in the week Monday 17 to Sunday 23
    if key in ("air", "heat"):
        assert "NOT s.indoor" in s and "NOT EXISTS" in s and "'private'" in s, s
        assert "c.node_id IS NOT NULL" in s, "a child's station counts only when the child signs its pushes"
    assert key == "rhythm" or p[-2:] == (date(2026, 11, 17), date(2026, 11, 24)), (key, p)
idt = feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", URL)["id"]
assert idt.split("\n")[1] == "Udara bersih sepanjang minggu; paling buruk 31 µg/m³ dekat Jimbaran, hari Kamis.", idt
assert idt.split("\n")[2] == "Siang terpanas hari Sabtu, 32 °C."
assert idt.split("\n")[-1] == "Laporan lengkap: https://x.ts.net:8443/ui?layout=doors#place/report"
assert "📊 Ungasan, 17–23 Nov." == idt.split("\n")[0]
assert "full report" not in feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", "")["en"]
# a printed PDF is linked in its place; no PUBLIC_URL means no link either way; no double slash
import placepdf  # noqa: E402
_fresh = placepdf.fresh
placepdf.fresh = lambda *a, **k: True
try:
    assert feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", URL)["en"].split("\n")[-1] == \
        "The full report: https://x.ts.net:8443/place/report.pdf"
    assert feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", URL)["id"].split("\n")[-1] == \
        "Laporan lengkap: https://x.ts.net:8443/place/report.pdf"
    assert "full report" not in feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", "")["en"]
    assert feeds.report_link("https://x.ts.net:8443/") == "https://x.ts.net:8443/place/report.pdf"
    placepdf.fresh = lambda *a, **k: False
    assert feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", URL)["en"].split("\n")[-1] == \
        "The full report: https://x.ts.net:8443/ui?layout=doors#place/report"
    assert feeds.report_link("https://x.ts.net:8443/") == "https://x.ts.net:8443/ui?layout=doors#place/report"
    # a new print is a new address: the version is printed_at's first 14 digits, and none means no ?v=
    placepdf.fresh = lambda *a, **k: True
    _status = placepdf.status
    try:
        placepdf.status = lambda: {"printed_at": "2026-12-09T11:29:47.781648+08:00"}
        _a = feeds.report_link("https://x.ts.net:8443/")
        assert _a == "https://x.ts.net:8443/place/report.pdf?v=20261209112947", _a
        placepdf.status = lambda: {"printed_at": "2026-12-16T06:01:02.000000+08:00"}
        assert feeds.report_link("https://x.ts.net:8443/") != _a, "two prints, two links"
        placepdf.status = lambda: {}
        assert feeds.report_link("https://x.ts.net:8443/") == "https://x.ts.net:8443/place/report.pdf" and placepdf.version() == ""
    finally:
        placepdf.status = _status
finally:
    placepdf.fresh = _fresh
# an unhealthy week names its days; a morning peak leaves the rhythm line out; rain falls back to the next series
# no unhealthy day but one hour at 91: mostly clean, the bracket on the station name dropped
STUB["air"] = _air(date(2026, 11, 23), 20.0, "TPA Kutuh (Smart Citizen)", 91.2, 0)
mc = feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", "")
assert mc["en"].split("\n")[1] == "Air was mostly clean; Monday was the worst, 91 µg/m³ near TPA Kutuh.", mc
assert mc["id"].split("\n")[1] == "Udara sebagian besar bersih; paling buruk hari Senin, 91 µg/m³ dekat TPA Kutuh.", mc
# clean or mostly is the week's highest hour, not the worst day's: a quiet worst-by-median day and a 60 on Wednesday
STUB["air"] = _air(date(2026, 11, 23), 22.0, "Jimbaran", 30.0, 0,
                   top={"top_day": date(2026, 11, 18), "top": 60.4, "top_name": "Sempidi (IQAir)", "top_child": False})
assert feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", "")["en"].split("\n")[1] == \
    "Air was mostly clean; Wednesday was the worst, 60 µg/m³ near Sempidi."
# a child's station is never named: neither the household's node name nor its kit id reaches a line
STUB["air"] = _air(date(2026, 11, 20), 21.0, "ungasan-home/sc-19880", 44.0, 0, child=True)
kid = feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", "")
assert kid["en"].split("\n")[1] == "Air was mostly clean; Friday was the worst, 44 µg/m³ near a neighbour's station.", kid
assert kid["id"].split("\n")[1] == "Udara sebagian besar bersih; paling buruk hari Jumat, 44 µg/m³ dekat stasiun tetangga.", kid
STUB["air"] = _air(date(2026, 11, 20), 61.0, "ungasan-home/sc-19880", 140.0, 3, child=True)
kid = feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", "")
assert "near a neighbour's station" in kid["en"] and "dekat stasiun tetangga" in kid["id"], kid
assert not any(x in t for t in kid.values() for x in ("ungasan-home", "sc-19880")), kid
assert feeds._name("A (b) c") == "A (b) c" and feeds._name("Seminyak Beach - Hotel Indigo (IQAir)") == "Seminyak Beach - Hotel Indigo"
# the heat statement takes the median of the sensors per hour; Indonesian writes decimals with a comma
assert "percentile_cont(0.5)" in [x[1] for x in SEEN if x[0] == "heat"][0]
assert feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", "")["id"].split("\n")[3] == "Ombak tertinggi hari Sabtu, 2,1 m."
STUB["air"] = _air(date(2026, 11, 18), 60.0, "Sempidi", 88.4, 2)
STUB["rhythm"] = {"hour": 16}   # 16:00 is not evening: left out
STUB["rain"] = {"rain": None, "precipitation": {"mm": 12.34, "day": date(2026, 11, 20)}}
en = feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", "")["en"].split("\n")
assert en[1] == "Air was unhealthy on 2 days; Wednesday was the worst, 88 µg/m³ near Sempidi.", en
assert "12.3 mm of rain fell, most on Friday." in en
assert "Hujan 12,3 mm, paling banyak hari Jumat." in feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", "")["id"].split("\n") and not any("Evenings" in x for x in en), en
# one unhealthy day is "one day", never "1 days"; Indonesian counts without a plural and keeps its line
STUB["air"] = _air(date(2026, 11, 18), 60.0, "Sempidi", 88.4, 1)
one = feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", "")
assert one["en"].split("\n")[1] == "Air was unhealthy on one day, Wednesday: 88 µg/m³ near Sempidi.", one["en"]
assert "Udara tidak sehat 1 hari; Rabu paling buruk" in one["id"], one["id"]
STUB["air"] = _air(date(2026, 11, 18), 60.0, "Sempidi", 88.4, 2)
STUB["rain"] = {"rain": {"mm": 0.0, "day": date(2026, 11, 20)}}
assert not any("rain fell" in x for x in feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", "")["en"].split("\n"))
# a week with no rows is the head alone, and the job queues nothing for it
STUB.clear()
assert feeds.weekly_texts(wk, date(2026, 11, 24), "Ungasan", URL)["en"] == "📊 Ungasan, 17–23 Nov."
assert feeds.weekly_texts(wk, date(2026, 11, 30), "Ungasan", "")["id"] == "📊 Ungasan, 23–29 Nov."
assert feeds.weekly_texts(wk, date(2026, 12, 7), "Ungasan", "")["en"] == "📊 Ungasan, 30 Nov–6 Dec."

# weekly_job: Mondays from 07:00 local, once a week
QUEUE.clear()
settings._cache["rows"]["PUBLIC_URL"] = URL
from zoneinfo import ZoneInfo  # noqa: E402
TZ = ZoneInfo("Asia/Makassar")
mon = lambda h, m, d=23: datetime(2026, 11, d, h, m, tzinfo=TZ)  # noqa: E731
assert feeds.weekly_job(wk, mon(7, 0)) is False and not QUEUE      # no data: nothing queued, head-only never goes
STUB.update(FIX)
assert feeds.weekly_job(wk, mon(6, 59)) is False and not QUEUE
CLOCK[0] = mon(7, 0)
assert feeds.weekly_job(wk, mon(7, 0)) is True and len(QUEUE) == 1
q = QUEUE[0]
assert (q["feed"], q["rule_id"], q["urgent"]) == ("weekly", None, False)
assert q["texts"]["en"].startswith("📊 Ungasan, 16–22 Nov.\n") and q["texts"]["en"].endswith("/ui?layout=doors#place/report")
CLOCK[0] = mon(7, 10)
assert feeds.weekly_job(wk, mon(7, 10)) is False and len(QUEUE) == 1
CLOCK[0] = datetime(2026, 11, 30, 7, 0, tzinfo=TZ)
assert feeds.weekly_job(wk, datetime(2026, 11, 30, 7, 0, tzinfo=TZ)) is True and len(QUEUE) == 2
assert feeds.weekly_job(wk, datetime(2026, 12, 1, 9, 0, tzinfo=TZ)) is False   # Tuesday: the week is not caught up late
# PUBLIC_URL must be https:// and not end with /; the refusal comes before any database is touched
for bad in ("http://x.ts.net", "https://x.ts.net/", "x.ts.net"):
    try:
        settings.set("PUBLIC_URL", bad)
        raise AssertionError(bad)
    except ValueError:
        pass
print("ok  feeds weekly")

# ---- Task 3: a feed line carries data; Today and Week read as rows
from datetime import timezone as _tz  # noqa: E402

logging.disable(logging.NOTSET); LOGS.clear()
os.environ["NODE_TZ"] = "Asia/Makassar"; os.environ["NODE_KIND"] = "community"
D0 = datetime(2026, 12, 8, 9, 0, tzinfo=TZ)
QUEUE.clear(); ROWS.clear(); CLOCK[0] = D0
rule = {"id": "x/win", "feed": {"name": "air", "en": "Air {w}", "data": "windows"}}
assert feeds.enqueue(cur, rule, {"w": 1, "windows": '[{"spot": "A"}]'}, "node", D0)
assert QUEUE[-1]["texts"] == {"en": "Air 1", "id": "Air 1", "data": [{"spot": "A"}]}, QUEUE[-1]["texts"]
CLOCK[0] = D0 + timedelta(days=1)
assert feeds.enqueue(cur, rule, {"w": 2, "windows": "not json"}, "node", CLOCK[0])
assert QUEUE[-1]["texts"] == {"en": "Air 2", "id": "Air 2"}, "a value that does not parse is left out, the line still goes"
CLOCK[0] = D0 + timedelta(days=2)
assert feeds.enqueue(cur, rule, {"w": 3}, "node", CLOCK[0]) and "data" not in QUEUE[-1]["texts"]   # no such column in the row
CLOCK[0] = D0 + timedelta(days=3)
assert feeds.enqueue(cur, rule, {"w": 4, "windows": [{"spot": "B"}]}, "node", CLOCK[0])           # already decoded: kept
assert QUEUE[-1]["texts"]["data"] == [{"spot": "B"}]
# a pack's numeric column comes back from Postgres as Decimals: they become plain numbers (JSON, so Jsonb takes them),
# and NaN or infinity, which JSON has no word for, become null
from decimal import Decimal  # noqa: E402
CLOCK[0] = D0 + timedelta(days=4)
assert feeds.enqueue(cur, rule, {"w": 5, "windows": [Decimal("1.5"), Decimal("2"), Decimal("NaN"), float("inf")]}, "node", CLOCK[0])
assert QUEUE[-1]["texts"]["data"] == [1.5, 2, None, None], QUEUE[-1]["texts"]["data"]
assert json.loads(json.dumps(QUEUE[-1]["texts"], allow_nan=False))["data"] == [1.5, 2, None, None]
CLOCK[0] = D0 + timedelta(days=5)
assert feeds.enqueue(cur, rule, {"w": 6, "windows": [{"spot": "C", "m": Decimal("0.25"), "runs": [[Decimal(7), 10]]}]}, "node", CLOCK[0])
assert QUEUE[-1]["texts"]["data"] == [{"spot": "C", "m": 0.25, "runs": [[7, 10]]}], QUEUE[-1]["texts"]["data"]
assert feeds._data({"data": "w"}, {"w": "[1, NaN]"}) == [1, None], "a parsed string is cleaned the same way"
assert feeds._data({"data": "w"}, {"w": [object()]}) is None, "a value JSON cannot hold is left out, the line still goes"
# the send pass sends the language text and nothing of the data
QUEUE[:] = [dict(line("air", "Air line"), texts={"en": "Air line", "id": "Air baris", "data": [{"spot": "A"}]})]
ROWS["5550009"] = sub(["air"], lang="id"); SENT.clear()
assert feeds.send_pass(cur, T0, quiet=False, post=fake)["sent"] == 1 and SENT == [("5550009", "Air baris")], SENT

# today: the newest line of each picked feed since local midnight, local HH:MM, the quiet ones from the catalogue
LOCAL = datetime(2026, 12, 8, 15, 0, tzinfo=TZ)
DATA = [{"spot": "A"}]
QUEUE[:] = [dict(line("air", "Air old", ts=datetime(2026, 12, 7, 20, 0, tzinfo=_tz.utc))),
            dict(line("air", "Air today", ts=datetime(2026, 12, 8, 1, 30, tzinfo=_tz.utc)),
                 texts={"en": "Air today", "id": "Udara hari ini", "data": DATA}),
            dict(line("weekly", "Week", ts=datetime(2026, 12, 8, 1, 30, tzinfo=_tz.utc)))]
ROWS["t1"] = sub(["weekly", "air", "rain"]); ROWS["t2"] = sub(["air", "rain"], lang="id")
import tgday  # noqa: E402
_figures_r = tgday.figures
HRS = {"start": "2026-12-08T00:00:00+08:00", "now": 15.0}
FIG, SEEN = {}, []
tgday.figures = lambda c, picks, lang, now: SEEN.append((list(picks), lang)) or {"hours": HRS, "figures": dict(FIG), "sources": []}
tod = feeds.today(cur, "t1", LOCAL)
assert tod == {"date": "2026-12-08",
               "lines": [{"feed": "air", "icon": "🌫️", "label": "Air", "time": "09:30", "text": "Air today", "data": DATA}],
               "quiet": [{"feed": "rain", "icon": "🌧️", "label": "Rain and floods"}],
               "hours": HRS, "figures": {}, "sources": []}, tod
assert SEEN[-1] == (["weekly", "air", "rain"], "en"), SEEN
tod = feeds.today(cur, "t2", LOCAL)
assert tod["lines"][0]["text"] == "Udara hari ini" and tod["lines"][0]["label"] == "Udara", tod
assert tod["quiet"] == [{"feed": "rain", "icon": "🌧️", "label": "Hujan dan banjir"}], tod
assert feeds.today(cur, "nobody", LOCAL) == {"date": "2026-12-08", "lines": [], "quiet": [], "hours": HRS, "figures": {},
                                             "sources": []}
assert SEEN[-1] == ([], "en"), "a chat with no row asks for no figure"
assert len(feeds.today(cur, "nobody")["date"]) == 10                                          # now defaults to NODE_TZ
QUEUE[:] = [dict(line("air", "Plain", ts=datetime(2026, 12, 8, 1, 30, tzinfo=_tz.utc)))]
assert feeds.today(cur, "t1", LOCAL)["lines"][0]["data"] is None                              # a line with no data says so

# a picked feed with a figure is not quiet; the figures and their credits come back as tgday gave them
FIG["rain"] = {"head": "dry so far", "bars": [0] * 48, "past": 0, "scale": [0, 2], "line": None, "text": "Tomorrow looks dry."}
QUEUE[:] = []
tod = feeds.today(cur, "t1", LOCAL)
assert tod["figures"] == FIG and tod["quiet"] == [{"feed": "air", "icon": "🌫️", "label": "Air"}], tod
FIG.clear()
# tgday failing costs the figures, never the lines, and the log names the error's type alone
QUEUE[:] = [dict(line("air", "Air today", ts=datetime(2026, 12, 8, 1, 30, tzinfo=_tz.utc)))]


def _boom(*a):
    raise ValueError("chat 5550001 secret")


tgday.figures = _boom
LOGS.clear()
tod = feeds.today(cur, "t1", LOCAL)
assert tod["figures"] == {} and tod["sources"] == [] and tod["hours"] is None and tod["lines"][0]["text"] == "Air today", tod
assert LOGS == ["tg today figures failed: ValueError"], LOGS
tgday.figures = lambda c, picks, lang, now: {"hours": HRS, "figures": {}, "sources": []}

# surf reaches back to last night: its 17:00 line is about the next day, so before midnight it is tomorrow's and after
# midnight it is today's; a line from two evenings ago is gone
_manifests_t = feeds.packs.manifests
feeds.packs.manifests = lambda: [{"id": "surf", "feeds": [SURF]}]
try:
    ROWS["t3"] = sub(["surf", "air"])
    QUEUE[:] = [dict(line("surf", "Surf last night", ts=datetime(2026, 12, 7, 17, 0, tzinfo=TZ)))]
    got = feeds.today(cur, "t3", LOCAL)["lines"]
    assert [(g["feed"], g["day"], g["text"]) for g in got] == [("surf", "today", "Surf last night")], got
    QUEUE[:] = [dict(line("surf", "Surf two nights ago", ts=datetime(2026, 12, 6, 17, 0, tzinfo=TZ))),
                dict(line("air", "Air last night", ts=datetime(2026, 12, 7, 22, 0, tzinfo=TZ)))]
    got = feeds.today(cur, "t3", LOCAL)
    assert got["lines"] == [] and [q["feed"] for q in got["quiet"]] == ["air", "surf"], got   # air keeps midnight
    QUEUE[:] = [dict(line("surf", "Surf last night", ts=datetime(2026, 12, 7, 17, 0, tzinfo=TZ))),
                dict(line("surf", "Surf tonight", ts=datetime(2026, 12, 8, 17, 0, tzinfo=TZ)))]
    got = feeds.today(cur, "t3", datetime(2026, 12, 8, 18, 0, tzinfo=TZ))["lines"]
    assert [(g["day"], g["text"]) for g in got] == [("tomorrow", "Surf tonight")], got
finally:
    feeds.packs.manifests = _manifests_t
    tgday.figures = _figures_r

# week: the newest weekly, split into head, lines, link and bars
BARS = [{"day": f"2026-11-{d}", "pm25": 20.0 + d} for d in range(23, 30)]
URLW = "https://x/ui#data/report"
QUEUE[:] = [dict(line("weekly", "x", ts=D0), texts={"en": "📊 Ungasan, 1–7 Dec.\nline one\n" + URLW, "data": {"bars": BARS}})]
wkr = feeds.week(cur, "t1")
assert wkr == {"head": "📊 Ungasan, 1–7 Dec.", "lines": ["line one"], "link": URLW, "bars": BARS}, wkr
assert feeds.week(cur, "t2")["head"] == "📊 Ungasan, 1–7 Dec."                                   # no id text: reads as English
QUEUE[:] = [dict(line("weekly", "x", ts=D0), texts={"en": "📊 H\nL1\nL2\nThe full report: https://x.ts.net:8443/ui?layout=doors#place/report"})]
assert feeds.week(wk, "t1") == {"head": "📊 H", "lines": ["L1", "L2"], "link": "https://x.ts.net:8443/ui?layout=doors#place/report", "bars": []}
# a page link queued on Monday becomes the PDF once a fresh one exists; any other link stays
QUEUE[:] = [dict(line("weekly", "x", ts=D0), texts={"en": "📊 H\nL1\nThe full report: https://x.ts.net:8443/ui#place/report"})]
placepdf.fresh = lambda *a, **k: True
try:
    assert feeds.week(wk, "t1")["link"] == "https://x.ts.net:8443/place/report.pdf"
    QUEUE[0]["texts"] = {"en": "📊 H\nL1\nThe full report: https://x.ts.net:8443/ui?layout=doors#place/report"}
    assert feeds.week(wk, "t1")["link"] == "https://x.ts.net:8443/place/report.pdf"
    QUEUE[:] = [dict(line("weekly", "x", ts=D0), texts={"en": "📊 H\nL1\nhttps://x.ts.net:8443/ui#wall"})]
    assert feeds.week(wk, "t1")["link"] == "https://x.ts.net:8443/ui#wall"
    # a PDF link queued with an older print (or none) opens this print's address
    _st = placepdf.status
    try:
        placepdf.status = lambda: {"printed_at": "2026-12-09T11:29:47.781648+08:00"}
        for q in ("https://x.ts.net:8443/place/report.pdf?v=20261209103321", "https://x.ts.net:8443/place/report.pdf"):
            QUEUE[:] = [dict(line("weekly", "x", ts=D0), texts={"en": "📊 H\nL1\nThe full report: " + q})]
            assert feeds.week(wk, "t1")["link"] == "https://x.ts.net:8443/place/report.pdf?v=20261209112947", feeds.week(wk, "t1")["link"]
    finally:
        placepdf.status = _st
    placepdf.fresh = lambda *a, **k: False
    QUEUE[:] = [dict(line("weekly", "x", ts=D0), texts={"en": "📊 H\nL1\nThe full report: https://x.ts.net:8443/ui?layout=doors#place/report"})]
    assert feeds.week(wk, "t1")["link"] == "https://x.ts.net:8443/ui?layout=doors#place/report"
finally:
    placepdf.fresh = _fresh
QUEUE[:] = [dict(line("weekly", "x", ts=D0), texts={"en": "📊 H\nL1"})]
assert feeds.week(wk, "t1") == {"head": "📊 H", "lines": ["L1"], "link": None, "bars": []}
# a weekly queued before the bars were stored: the days come from the readings, for the week it is about
STUB.clear(); STUB["bars"] = [{"day": date(2026, 11, 30) + timedelta(days=i), "mean": 10.0 + i, "indoor": False} for i in range(7)]
SEEN.clear()
old = feeds.week(wk, "t1")                                                                 # D0 is Tuesday 8 Dec 09:00 local
assert [b["day"] for b in old["bars"]] == [f"2026-11-{30}", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04",
                                           "2026-12-05", "2026-12-06"], old["bars"]
assert [b["pm25"] for b in old["bars"]] == [10.0 + i for i in range(7)], old["bars"]
assert SEEN[-1][2] == (date(2026, 11, 30), date(2026, 12, 7)), SEEN[-1][2]           # Monday 7 Dec is the end, local time
STUB["bars"] = []
assert feeds.week(wk, "t1")["bars"] == [], "no readings at all: no bars rather than seven empty ones"
STUB.clear()
QUEUE.clear()
assert feeds.week(cur, "t1") == {"head": feeds.WORDS["en"]["no_week"], "lines": [], "link": None, "bars": []}
assert feeds.week(cur, "t2")["head"] == feeds.WORDS["id"]["no_week"]

# _week_bars: seven days Monday to Sunday, the day's median of outdoor public hourly means; an indoor 300 never counts
W0, W1 = date(2026, 11, 23), date(2026, 11, 30)
STUB.clear(); SEEN.clear()
STUB["bars"] = [{"day": date(2026, 11, 23), "mean": m, "indoor": False} for m in (10.0, 20.0, 60.0)] + \
               [{"day": date(2026, 11, 25), "mean": 300.0, "indoor": True}, {"day": date(2026, 11, 25), "mean": 12.0, "indoor": False},
                {"day": date(2026, 11, 27), "mean": 300.0, "indoor": True}]
bars = feeds._week_bars(wk, W0, W1)
assert [b["day"] for b in bars] == [f"2026-11-{d}" for d in range(23, 30)], bars
assert [b["pm25"] for b in bars] == [20.0, None, 12.0, None, None, None, None], bars
assert max(b["pm25"] or 0 for b in bars) < 300
(_, bsql, bp), = SEEN
assert feeds._OUT.split(" AND r.mean")[0] in bsql and "NOT s.indoor" in bsql and "c.node_id IS NOT NULL" in bsql, bsql
assert " ".join(feeds.packs.public_sql("r").split()) in bsql and bp == (W0, W1), (bsql, bp)
# weekly_job stores the bars beside the two texts, and `_text` still reads text only
STUB.clear(); STUB.update(FIX); STUB["bars"] = [{"day": date(2026, 11, 16), "mean": 40.0, "indoor": False}]   # mon() is 23 Nov: the week is 16-22
QUEUE.clear(); CLOCK[0] = mon(7, 0)
assert feeds.weekly_job(wk, mon(7, 0)) is True
tx = QUEUE[0]["texts"]
assert set(tx) == {"en", "id", "data"} and len(tx["data"]["bars"]) == 7 and tx["data"]["bars"][0] == {"day": "2026-11-16", "pm25": 40.0}, tx
assert feeds._text(tx, "id") == tx["id"] and feeds._text(tx, "en") == tx["en"]
assert not any(c in m for m in LOGS for c in ("5550009", "t1", "t2", "nobody")), LOGS
os.environ.pop("NODE_TZ", None)
ROWS.clear(); QUEUE.clear()
logging.disable(logging.CRITICAL)
print("ok  today and week")
