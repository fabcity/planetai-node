"""The page's routes in Telegram: POST /tg/api/* is open to a stranger on the web and is let through by Telegram's
signature on `initData` and nothing else. No bearer token, and not the machine itself (Tailscale Funnel reaches the
app from the mini, so "local" is not "Telegram").

    PYTHONPATH=app python3 tests/test_tg.py
"""
import hashlib
import hmac
import json
import logging
import os
import sys
import time
import types
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
TOKEN = "123456:TEST-TOKEN"
os.environ.update(NODE_KIND="community", NODE_NAME="Ungasan", ADMIN_TOKEN="admin-tok",
                  DATABASE_URL="postgresql://unused/never-connected")
os.environ.pop("TELEGRAM_BOT_TOKEN", None)

import settings  # noqa: E402
import tg  # noqa: E402

NOW = 1_700_000_000.0


def sign(fields: dict, token: str = TOKEN) -> str:
    """Telegram's documented recipe, written out here and not taken from app/tg.py: drop `hash`, sort the keys, join
    `key=value` with newlines, key the HMAC with HMAC_SHA256("WebAppData", token), and send every field URL-encoded."""
    pairs = {k: v for k, v in fields.items() if k != "hash"}
    check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(pairs)


def fields(uid=42, age=60, lang="en", **extra) -> dict:
    return {"auth_date": str(int(NOW - age)), "query_id": "AAHdF6IQ",
            "user": json.dumps({"id": uid, "first_name": "Ada", "language_code": lang}, separators=(",", ":")), **extra}


# ---- verify ----
good = sign(fields())
got = tg.verify(good, TOKEN, NOW)
assert got and got["user"]["id"] == 42 and got["query_id"] == "AAHdF6IQ" and "hash" not in got, got
assert got["user"]["first_name"] == "Ada", "user is JSON, parsed"
assert "user%3D%7B%22id%22" not in good and "user=%7B%22id%22%3A42" in good, good      # arrives URL-encoded
assert tg.verify(sign(fields(), "999:OTHER"), TOKEN, NOW) is None, "signed with another token"
assert tg.verify(good, "999:OTHER", NOW) is None
# a literal vector made with openssl, so the recipe is pinned from outside Python
vector = ("auth_date=1700000000&query_id=AAHdF6IQ&user=%7B%22id%22%3A42%2C%22first_name%22%3A%22Ada%22%2C"
          "%22language_code%22%3A%22id%22%7D&hash=39feaf44cd38fa72f80241ef5a1634256e065a7ca53db0b3db6625755ef348b9")
assert tg.verify(vector, TOKEN, NOW + 60)["user"]["language_code"] == "id"
assert tg.verify(vector.replace("Ada", "Eve"), TOKEN, NOW + 60) is None
tampered = good.replace("%22Ada%22", "%22Eve%22")
assert tampered != good and tg.verify(tampered, TOKEN, NOW) is None, "user changed after signing"
assert tg.verify(good.replace("42", "43"), TOKEN, NOW) is None, "another user id"
assert tg.verify(sign(fields(age=86400)), TOKEN, NOW) is not None, "a day old is the last good second"
assert tg.verify(sign(fields(age=86401)), TOKEN, NOW) is None, "86401 s old"
assert tg.verify(good.rsplit("&hash=", 1)[0], TOKEN, NOW) is None, "no hash"
assert tg.verify("auth_date=1700000000&hash=", TOKEN, NOW) is None, "an empty hash"
assert tg.verify("", TOKEN, NOW) is None and tg.verify("hash=abc", TOKEN, NOW) is None
assert tg.verify(good, "", NOW) is None, "no token: nothing verifies"
no_date = {k: v for k, v in fields().items() if k != "auth_date"}
assert tg.verify(sign(no_date), TOKEN, NOW) is None, "a signed string with no auth_date is not fresh"
assert tg.verify(sign({**fields(), "auth_date": "yesterday"}), TOKEN, NOW) is None
assert tg.verify(sign({**fields(), "user": "{not json"}), TOKEN, NOW) is None
# a hash that is not exactly 64 lowercase hex characters is refused before anything is compared, and never raises
body_good, h_good = good.rsplit("&hash=", 1)
assert len(h_good) == 64
for bad, why in (("%C3%A9", "non-ASCII"), ("\u00e9".encode("latin-1").decode("latin-1"), "a raw latin-1 character"),
                 (h_good[:63], "short"), (h_good + "0", "long"), (h_good.upper(), "uppercase hex"),
                 ("z" * 64, "64 characters, not hex"), ("%C3%A9" * 32, "64 bytes, non-ASCII"), (" " + h_good[1:], "a space")):
    assert tg.verify(f"{body_good}&hash={bad}", TOKEN, NOW) is None, why
assert tg.verify(f"{body_good}&hash={h_good}&hash={h_good}", TOKEN, NOW) is None, "a duplicate hash, even the same one"
assert tg.verify(f"hash={'0' * 64}&{body_good}&hash={h_good}", TOKEN, NOW) is None, "a duplicate hash, first one wrong"
assert tg.verify(f"{body_good}&query_id=other&hash={h_good}", TOKEN, NOW) is None, "any duplicate key"
assert tg.verify(good, TOKEN, NOW) is not None
# a date more than 300 s ahead is refused (a small clock skew is not)
assert tg.verify(sign(fields(age=-300)), TOKEN, NOW) is not None, "300 s ahead is within the skew"
assert tg.verify(sign(fields(age=-301)), TOKEN, NOW) is None, "301 s ahead"
extra = sign({**fields(), "signature": "abc_def"})         # `signature` stays in the check string; only `hash` goes
assert tg.verify(extra, TOKEN, NOW)["signature"] == "abc_def"
assert tg.verify(extra.replace("abc_def", "abc_dez"), TOKEN, NOW) is None
print("ok  verify")

try:
    from fastapi.testclient import TestClient
except ImportError:
    print("tg: route checks skipped (pip install -r app/requirements.txt)")
    raise SystemExit(0)

LOGS = []


class _Cap(logging.Handler):
    def emit(self, rec): LOGS.append(rec.getMessage())


logging.disable(logging.NOTSET)
for name in ("", "planetai"):
    lg = logging.getLogger(name)
    lg.addHandler(_Cap())
    lg.setLevel(logging.DEBUG)

ROWS = {}
SQL = []
BOOM = []


class _Cur:
    """The store's SQL over a dict, one statement per call."""
    rowcount = 0
    _out = None

    def __enter__(self): return self
    def __exit__(self, *a): return False
    def cursor(self): return self

    def execute(self, sql, p=()):
        sql = " ".join(sql.split())
        SQL.append(sql)
        if BOOM:
            raise BOOM[0](f"could not save chat {p[0] if p else ''} for the row")
        self._out, self.rowcount = [], 0
        if sql.startswith("INSERT INTO subscribers"):
            ROWS[p[0]] = {"feeds": list(p[1]), "lang": p[2]}
        elif sql.startswith("SELECT feeds, lang"):
            self._out = [dict(ROWS[p[0]])] if p[0] in ROWS else []
        elif sql.startswith("DELETE FROM subscribers"):
            self.rowcount = 1 if ROWS.pop(p[0], None) else 0
        elif sql.startswith(("SELECT ts, texts FROM feed_queue", "SELECT texts FROM feed_queue")):
            self._out = []
        else:
            raise AssertionError(sql)

    def fetchone(self): return self._out[0] if self._out else None
    def fetchall(self): return self._out


def rows(token=TOKEN, level="off"):
    r = {"SHARE_LEVEL": level, "PUBLIC_URL": "https://node.example"}
    if token:
        r["TELEGRAM_BOT_TOKEN"] = token
    settings._cache = {"at": time.time() + 1e9, "rows": r}


rows()
os.environ.setdefault("PACKS_DIR", str(ROOT / "packs"))
logging.disable(logging.WARNING)
import main  # noqa: E402
logging.disable(logging.NOTSET)
main._INDOOR.update(at=time.time() + 1e9, ids=set(), names=set())    # the stranger's copy is read; the node has started
tg._db = lambda: _Cur()
tg.time = types.SimpleNamespace(time=lambda: NOW)                    # the module's clock is the test's

stranger = TestClient(main.app)                                      # client host "testclient": not this machine


def hdr(**kw):
    return {"X-Telegram-Init-Data": sign(fields(**kw))}


def post(c, path, header=None, **kw):
    return c.post("/tg/api" + path, headers=header if header is not None else hdr(), **kw)


names = [f["name"] for f in tg.feeds.catalogue("en")]
assert "air" in names

# ---- me, save, today, week, from a stranger at every share level ----
for level in ("off", "open"):
    rows(level=level)
    ROWS.clear()
    r = post(stranger, "/me")
    assert r.status_code == 200, (level, r.status_code, r.text)
    b = r.json()
    assert b["picks"] is None and [f["name"] for f in b["catalogue"]] == names, b
    assert b["lang"] == "en" and b["place"] == "Ungasan" and b["public_url"] == "https://node.example", b
    assert ROWS == {}, "looking makes no row"
    assert post(stranger, "/me", hdr(lang="id")).json()["lang"] == "id", "the phone's language when there is no row"
    assert post(stranger, "/me", hdr(lang="id")).json()["catalogue"][0]["label"] == tg.feeds.catalogue("id")[0]["label"]
    # a person with no row who taps "Bahasa Indonesia" sees the feed words in Indonesian before picking anything
    b = post(stranger, "/me", json={"lang": "id"}).json()
    assert b["lang"] == "id" and b["catalogue"] == tg.feeds.catalogue("id") and b["picks"] is None and ROWS == {}, b
    assert post(stranger, "/me", hdr(lang="id"), json={"lang": "en"}).json()["lang"] == "en", "an explicit hint beats the phone's"
    for junk in ({"lang": "fr"}, {"lang": 5}, {"lang": None}, {"lang": ["id"]}, ["id"], "id", 7, None, {}):
        r = post(stranger, "/me", json=junk)
        assert r.status_code == 200 and r.json()["lang"] == "en", ("a bad hint is ignored", junk, r.status_code, r.text)
    for raw in (b"{not json", b"\xff\xfe", b""):
        r = post(stranger, "/me", {**hdr(), "Content-Type": "application/json"}, content=raw)
        assert r.status_code == 200 and r.json()["lang"] == "en", ("a malformed body is not a 500", raw, r.status_code)
    assert ROWS == {}, "a hint makes no row"
    r = post(stranger, "/save", json={"feeds": ["air"], "lang": "en"})
    assert r.status_code == 200 and ROWS == {"42": {"feeds": ["air"], "lang": "en"}}, (r.status_code, r.text, ROWS)
    assert post(stranger, "/me", json={"lang": "id"}).json()["lang"] == "en", "with a row the saved language wins; the page changes it by a save"
    b = r.json()
    assert b["picks"] == ["air"] and b["lang"] == "en" and "stopped" not in b, b
    assert post(stranger, "/me", hdr(lang="id")).json()["lang"] == "en", "the row's language wins over the phone's"
    assert post(stranger, "/save", json={"feeds": ["air", "nonsense"], "lang": "id"}).json()["picks"] == ["air"]
    assert ROWS["42"]["lang"] == "id"
    t = post(stranger, "/today")
    assert t.status_code == 200 and t.json()["quiet"][0]["feed"] == "air" and t.json()["lines"] == [], t.text
    w = post(stranger, "/week")
    assert w.status_code == 200 and w.json()["head"] == tg.feeds.WORDS["id"]["no_week"], w.text
    r = post(stranger, "/save", json={"feeds": [], "lang": "id"})
    assert r.status_code == 200 and r.json()["stopped"] is True and r.json()["picks"] is None and ROWS == {}, r.text
    assert r.json()["lang"] == "id", "a stopped page keeps the language it asked for"
    g = stranger.get("/tg/")
    assert g.status_code == 200 and g.headers["cache-control"] == "no-cache, must-revalidate", (level, g.status_code)
    assert g.text == (ROOT / "app/static/tg/index.html").read_text() and "<title>Feeds</title>" in g.text
    assert stranger.get("/tg").status_code == 200, "no slash is the same page, not a redirect off the secure address"
    js = stranger.get("/tg/tg.js")
    assert js.status_code == 200 and js.headers["content-type"].startswith("text/javascript"), (level, js.status_code)
    assert js.headers["cache-control"] == "no-cache, must-revalidate" and js.text == (ROOT / "app/static/tg/tg.js").read_text()
    rp = stranger.get("/tg/report")
    assert rp.status_code == 200 and rp.headers["cache-control"] == "no-cache, must-revalidate", (level, rp.status_code)
    assert rp.text == (ROOT / "app/static/tg/report.html").read_text()
print("ok  routes, both share levels")

# ---- the signature is the only key ----
rows()
ROWS.clear(); SQL.clear()
local = TestClient(main.app, client=("127.0.0.1", 50000))             # what Funnel looks like from the mini
H_ADMIN = {"Authorization": "Bearer admin-tok"}
for c, extra, why in ((stranger, {}, "a stranger"), (local, {}, "this machine"), (stranger, H_ADMIN, "the admin token"),
                      (local, H_ADMIN, "this machine with the admin token")):
    for path, body in (("/me", None), ("/save", {"feeds": ["air"], "lang": "en"}), ("/today", None), ("/week", None)):
        r = c.post("/tg/api" + path, json=body, headers=extra)
        assert r.status_code == 401, (why, path, r.status_code, r.text)
        assert "error" in r.json(), r.text
        r = c.post("/tg/api" + path, json=body, headers={**extra, "X-Telegram-Init-Data": sign(fields(), "999:OTHER")})
        assert r.status_code == 401, (why, path, "another token", r.status_code)
        r = c.post("/tg/api" + path, json=body, headers={**extra, "X-Telegram-Init-Data": sign(fields(age=86401))})
        assert r.status_code == 401, (why, path, "stale", r.status_code)
        r = c.post("/tg/api" + path, json=body, headers={**extra, "X-Telegram-Init-Data": good.rsplit("&hash=", 1)[0]})
        assert r.status_code == 401, (why, path, "no hash", r.status_code)
assert ROWS == {} and SQL == [], ("a refused call touches no row", ROWS, SQL)
assert post(stranger, "/save", header={}, json={"feeds": ["air"], "lang": "en"}).status_code == 401, "no header"
assert post(local, "/me").status_code == 200, "a good signature from this machine is still just a good signature"
print("ok  signature only")

# ---- the middleware leaves /tg/api alone: a label the scrub would swap, or a node still starting, does not touch it ----
# (the routes guard themselves by the signature, and a catalogue word or a JSON key must reach the page as it is)
ROWS.clear()
main._HOUSE.update(at=time.time() + 1e9, map=[("Air", "Sensor 1"), ("picks", "Room A")])
raw = post(stranger, "/me")
assert raw.status_code == 200 and raw.json()["catalogue"][1]["label"] == "Air" and "picks" in raw.json(), raw.text
ROWS["42"] = {"feeds": ["air"], "lang": "en"}
assert post(stranger, "/today").json()["quiet"][0]["label"] == "Air", "a feed named like a sensor keeps its word"
assert stranger.get("/health").status_code in (200, 503) and "Sensor 1" not in stranger.get("/health").text
main._INDOOR.update(at=0.0, ids=set())                               # the node has not read its indoor sensors yet
assert post(stranger, "/me").status_code == 200, "the 'starting' answer does not run over the page's calls"
main._INDOOR.update(at=time.time() + 1e9, ids=set(), names=set())
main._HOUSE.update(at=0.0, map=[])
ROWS.clear()
print("ok  middleware leaves the page alone")

# ---- a hostile hash header is a 401 and a quiet one ----
LOGS.clear(); SQL.clear()
head_ok = hdr()["X-Telegram-Init-Data"]
body_ok = head_ok.rsplit("&hash=", 1)[0]
hostile = {"utf-8 bytes": (body_ok + "&hash=").encode() + "é".encode(),            # what a browser sends for é
           "latin-1 byte": (body_ok + "&hash=").encode() + b"\xe9",                 # a raw 0xE9 on the wire
           "percent-encoded": (body_ok + "&hash=%C3%A9").encode(),
           "wide": (body_ok + "&hash=").encode() + "é".encode() * 32,
           "duplicate": f"{head_ok}&hash={head_ok.rsplit('hash=', 1)[1]}".encode(),
           "control bytes": (body_ok + "&hash=").encode() + b"\x01\x7f\xff",
           "only non-ASCII": "é€".encode()}
for why, raw in hostile.items():
    for c in (stranger, local):
        for path in ("/me", "/save", "/today", "/week"):
            r = c.post("/tg/api" + path, headers={"X-Telegram-Init-Data": raw}, json={"feeds": ["air"], "lang": "en"})
            assert r.status_code == 401 and "error" in r.json(), (why, path, r.status_code, r.text[:120])
assert SQL == [] and ROWS == {}, "a hostile header touches no row"
ours = [m for m in LOGS if not m.startswith(("Using selector", "HTTP Request:"))]    # the test client's own chatter
assert ours == [], ("no line from the node, and so no traceback", ours)
assert not any("Traceback" in m or "TypeError" in m for m in LOGS), LOGS
print("ok  hostile hash")

# ---- a group's page is refused ----
SQL.clear()
for extra in ({"chat": json.dumps({"id": -100, "type": "supergroup", "title": "G"})}, {"chat_type": "group"},
              {"chat_type": "supergroup"}, {"chat_type": "channel"}, {"chat_type": ""},
              {"chat_type": "private", "chat": json.dumps({"id": -100, "type": "group"})}):
    for path, body in (("/me", None), ("/save", {"feeds": ["air"], "lang": "en"}), ("/today", None), ("/week", None)):
        r = post(stranger, path, hdr(**extra), json=body)
        assert r.status_code == 403 and "error" in r.json(), (extra, path, r.status_code, r.text)
assert ROWS == {} and SQL == [], "no row touched"
for ok in ({}, {"chat_type": "sender"}, {"chat_type": "private"}):
    assert post(stranger, "/me", hdr(**ok)).status_code == 200, ok
print("ok  group refused")

# ---- a body that is not ours keeps the row ----
post(stranger, "/save", json={"feeds": ["air"], "lang": "en"})
for body in ("nope", [], {"feeds": "air"}, {"feeds": [1, 2]}, {"lang": "en"}, {"feeds": ["a"] * 200}):
    r = stranger.post("/tg/api/save", headers=hdr(), json=body)
    assert r.status_code == 400 and "error" in r.json(), (body, r.status_code, r.text)
assert stranger.post("/tg/api/save", headers=hdr(), content=b"{not json").status_code == 400
assert ROWS == {"42": {"feeds": ["air"], "lang": "en"}}, "a bad body never deletes a subscription"
assert stranger.post("/tg/api/save", headers={}, content=b"{not json").status_code == 401, "the signature comes first"
print("ok  save body")

# ---- no token, a private node ----
os.environ["NODE_KIND"] = "home"
for path, body in (("/me", None), ("/save", {"feeds": ["air"], "lang": "en"}), ("/today", None), ("/week", None)):
    r = post(stranger, path, json=body)
    assert r.status_code == 409 and r.json().get("error"), (path, r.status_code, r.text)
    r = post(stranger, path, {}, json=body)
    assert r.status_code == 409, "a private node refuses before it looks at the header"
assert stranger.get("/tg/").status_code == 404 and stranger.get("/tg/tg.js").status_code == 404
assert stranger.get("/tg/report").status_code == 404, "a house has no report page either"
os.environ["NODE_KIND"] = "community"
rows(token="")
for path, body in (("/me", None), ("/save", {"feeds": ["air"], "lang": "en"}), ("/today", None), ("/week", None)):
    r = post(stranger, path, json=body)
    assert r.status_code == 503 and len(r.json()["error"].split()) > 4, (path, r.status_code, r.text)
    assert post(stranger, path, {}, json=body).status_code == 503, "no token comes before the signature"
rows(token=" ")
assert post(stranger, "/me").status_code == 503, "a blank token is no token"
rows()
print("ok  private node, no token")

# ---- the gate lets the shell and the routes through at every level, and nothing else under /tg ----
for level in ("off", "open"):
    rows(level=level)
    assert stranger.get("/tg/").status_code == 200 and stranger.post("/tg/api/me", headers=hdr()).status_code == 200
    if level == "off":
        assert stranger.get("/stats").status_code == 403, "the gate itself is on"
rows()
assert stranger.get("/subscribers/counts").status_code == 403, "the subscriber routes stay shut"
print("ok  share levels")

# ---- a failure logs a type and nothing else ----
BOOM[:] = [RuntimeError]
LOGS.clear()
r = post(stranger, "/save", json={"feeds": ["air"], "lang": "en"})
assert r.status_code == 500 and "error" in r.json() and "42" not in r.text, (r.status_code, r.text)
assert any("RuntimeError" in m for m in LOGS), LOGS
BOOM[:] = []
head = hdr()["X-Telegram-Init-Data"]
hash_ = head.rsplit("hash=", 1)[1]
LOGS.clear()
post(stranger, "/me"); post(stranger, "/save", json={"feeds": ["air"], "lang": "en"}); post(stranger, "/today"); post(stranger, "/week")
post(stranger, "/me", {"X-Telegram-Init-Data": head.replace(hash_, "0" * 64)}); post(stranger, "/me", {})
post(stranger, "/me", hdr(chat_type="group"))
BOOM[:] = [RuntimeError]
post(stranger, "/save", json={"feeds": ["air"], "lang": "en"})
BOOM[:] = []
logging.disable(logging.NOTSET)
for m in LOGS:
    assert "42" not in m and TOKEN not in m and head not in m and hash_ not in m and "Ada" not in m and "AAHdF6IQ" not in m, m
print("ok  no chat number, header or token in a log line")
assert not any(True for m in LOGS if "initData" in m or "Init-Data" in m), LOGS

# ---- the file and the paths ----
src = (ROOT / "app" / "tg.py").read_text()
assert "_is_local" not in src and "_bearer_ok" not in src and "ADMIN_TOKEN" not in src and "authorization" not in src.lower(), \
    "the signature is the only key: no token and no local-caller shortcut in the module"
assert "compare_digest" in src
print("ok  tg")
