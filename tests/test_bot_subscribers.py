"""The community bot's subscriber side: a chat outside TELEGRAM_CHAT_IDS on a community node gets the card, the
toggles and four commands through the app's /subscribers/* routes, never the model, and its chat id never reaches
a log line or a URL. A private node is unchanged.

No import of agent_loop (importing it starts side effects): the functions are lifted whole by AST, as
tests/test_agent_buttons.py does."""

import ast
import asyncio
import logging
import re
import sys
import types
from contextlib import asynccontextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))


def _lift(path, names, ns):
    tree = ast.parse((ROOT / "app" / path).read_text())
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            exec(compile(ast.Module([node], []), str(path), "exec"), ns)
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) in names for t in node.targets):
            exec(compile(ast.Module([node], []), str(path), "exec"), ns)
    return ns


OTHER = {"en": "I send what you picked here. /feeds changes it, /stop ends it.",
         "id": "Saya mengirim yang kamu pilih di sini. /feeds untuk mengubah, /stop untuk berhenti."}
TG, ROUTES, ROUTE_URLS, ASKED, LOGS, ANSWERS = [], [], [], [], [], []
ROWS: dict = {}       # chat -> lang, the app's subscribers table as the routes see it


class _Resp:
    def __init__(self, code, body):
        self.status_code, self._body = code, body

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(str(self.status_code))


def _card(chat):
    lang = ROWS[chat]
    return _blank(lang)


def _blank(lang="en"):
    return {"text": f"card {lang}", "keyboard": [[{"text": "Air", "callback_data": "fd:air"}]], "lang": lang,
            "other": OTHER[lang], "name": "Ungasan"}


class _Hc:
    """The app's /subscribers/* routes, as the bot sees them."""
    async def get(self, url, **kw):
        return _Resp(200, {"kind": NS["KIND"]})

    async def post(self, url, json=None, **kw):
        ROUTE_URLS.append(url)
        route = url.split("/subscribers", 1)[1]
        ROUTES.append("/subscribers" + route)
        chat = json["chat"]
        if route == "/start":                      # as the app now answers: the card, never a row
            return _Resp(200, _card(chat) if chat in ROWS else _blank())
        if route == "/card":
            return _Resp(200, _card(chat)) if chat in ROWS else _Resp(404, {"detail": "not a subscriber"})
        if route == "/toggle":
            ROWS.setdefault(chat, "en")            # the first pick makes the row
            if json["what"].startswith("lang:"):
                ROWS[chat] = json["what"][5:]
            return _Resp(200, _card(chat))
        if route == "/answer":                     # the rain question: a chat with no row answers 404, nothing stored
            ANSWERS.append(json["data"])
            if chat not in ROWS:
                return _Resp(404, {"detail": "no such question"})
            if json["data"].startswith("wa:20200101"):
                return _Resp(200, {"text": "This question has closed."})
            if json["data"].endswith(":y"):
                return _Resp(200, {"text": "Where? The nearest of these, or somewhere else.",
                                   "keyboard": [[{"text": "south-west, 300 m", "callback_data": "wp:20261208:lp1"}],
                                                [{"text": "Somewhere else", "callback_data": "wp:20261208:x"}]]})
            return _Resp(200, {"text": "Thank you.", "keyboard": None})
        if route == "/stop":
            ROWS.pop(chat, None)
            return _Resp(200, {"text": "stopped"})
        return _Resp(200, {"text": route[1:] + " text"})


async def _telegram(method, **kw):
    TG.append({"method": method, **kw})
    return {}


class _List(logging.Handler):
    def emit(self, record):
        LOGS.append(record.getMessage())


log = logging.getLogger("test_bot_subscribers")
log.addHandler(_List())
log.propagate = False
log.setLevel(logging.DEBUG)


async def _ask(*a, **kw):
    ASKED.append(a)
    return "a model answer", "local"


CONF = {}             # the node's settings as the agent reads them (cfg)
NS = {"re": re, "cfg": lambda k, d="": CONF.get(k, d), "MENU_SENT": None, "time": __import__("time"), "log": log, "telegram": _telegram, "CHATS": lambda: {"42"},
      "LOCALE": lambda: "en", "MCP_URL": "http://app:8080/mcp", "KIND": "community", "ask": _ask,
      "placewords": __import__("placewords")}
_lift("agent_loop.py", {"node_url", "T", "no_act", "NO_ACT", "_sub", "subscriber_message", "subscriber_tap",
                        "SUB_COMMANDS", "handle_callback", "keep_picture", "picture_of", "_name_of",
                        "parse_callback", "parse_alert_callback", "main", "tg_status", "page_button", "menu_button",
                        "page_hello", "PAGE_WORDS", "sync_menu_button"}, NS)
subscriber_message, subscriber_tap = NS["subscriber_message"], NS["subscriber_tap"]
hc = _Hc()
run = asyncio.run

# ---- a stranger on a community node ----
run(subscriber_message(hc, "5550001", "hello"))                       # the first message
assert ROUTES == ["/subscribers/card", "/subscribers/start"], ROUTES
assert TG[-1]["reply_markup"] == {"inline_keyboard": [[{"text": "Air", "callback_data": "fd:air"}]]}, TG[-1]
assert TG[-1]["text"] == "card en" and TG[-1]["chat_id"] == "5550001"

assert "5550001" not in ROWS, "looking at the card makes no row"

run(subscriber_tap(hc, {"id": "q1", "data": "fd:waves", "message": {"chat": {"id": 5550001}, "message_id": 9}}))
assert ROUTES[-1] == "/subscribers/toggle" and "5550001" in ROWS, ROUTES
run(subscriber_message(hc, "5550001", "what is the air like?"))
assert TG[-1]["text"] == OTHER["en"], TG[-1]
assert ASKED == [], "a stranger's words never reach the model"
run(subscriber_tap(hc, {"id": "q1", "data": "fd:waves", "message": {"chat": {"id": 5550001}, "message_id": 9}}))
assert TG[-2]["method"] == "editMessageText" and TG[-2]["message_id"] == 9 and TG[-2]["text"] == "card en"
assert TG[-2]["reply_markup"] == {"inline_keyboard": [[{"text": "Air", "callback_data": "fd:air"}]]}
assert TG[-1] == {"method": "answerCallbackQuery", "callback_query_id": "q1"}, TG[-1]

# A language tap sets the language, and the `other` line follows it.
run(subscriber_tap(hc, {"id": "q2", "data": "fl:id", "message": {"chat": {"id": 5550001}, "message_id": 9}}))
assert ROWS["5550001"] == "id" and TG[-2]["text"] == "card id"
run(subscriber_message(hc, "5550001", "halo"))
assert TG[-1]["text"] == OTHER["id"], TG[-1]

# The four commands go to their routes; /feeds sends the card again.
for cmd, route in (("/feeds", "/subscribers/card"), ("/now", "/subscribers/now"), ("/week", "/subscribers/week")):
    run(subscriber_message(hc, "5550001", cmd))
    assert ROUTES[-1] == route, (cmd, ROUTES)
assert TG[-1]["text"] == "week text"
assert TG[-3]["text"] == "card id" and "reply_markup" in TG[-3], "/feeds sends the card with its keyboard"
run(subscriber_message(hc, "5550001", "/stop"))
assert ROUTES[-1] == "/subscribers/stop" and TG[-1]["text"] == "stopped" and "5550001" not in ROWS
# /start after /stop: the blank card, still no row.
run(subscriber_message(hc, "5550001", "/start"))
assert ROUTES[-2:] == ["/subscribers/card", "/subscribers/start"] and "5550001" not in ROWS
ROWS["5550001"] = "en"
# /start from a chat that has a row: the card, no second row.
run(subscriber_message(hc, "5550001", "/start"))
assert ROUTES[-1] == "/subscribers/card" and TG[-1]["text"] == "card en"

# The tap goes through handle_callback, from any chat, on a community node; event taps keep their path.
n = len(ROUTES)
run(NS["handle_callback"](hc, {"id": "q3", "data": "fd:air", "message": {"chat": {"id": 5550001}, "message_id": 9}}, {}))
assert ROUTES[n:] == ["/subscribers/toggle"] and TG[-1]["method"] == "answerCallbackQuery"
run(NS["handle_callback"](hc, {"id": "q4", "data": "ev:1:acted", "message": {"chat": {"id": 5550001}, "message_id": 3}}, {}))
assert len(ROUTES) == n + 1 and TG[-1] == {"method": "answerCallbackQuery", "callback_query_id": "q4"}

# ---- the rain question ----
def test_wa_tap_reaches_the_answer_route():
    ROWS["5550001"] = "en"; TG.clear()
    n = len(ROUTES)
    run(NS["handle_callback"](hc, {"id": "w1", "data": "wa:20261208:y", "message": {"chat": {"id": 5550001}, "message_id": 12}}, {}))
    assert ROUTES[n:] == ["/subscribers/answer"] and ANSWERS[-1] == "wa:20261208:y", ROUTES
    assert TG[-2]["method"] == "editMessageText" and TG[-2]["message_id"] == 12, TG
    assert TG[-2]["text"].startswith("Where?") and TG[-2]["reply_markup"]["inline_keyboard"][-1][0]["callback_data"] == "wp:20261208:x"
    assert TG[-1] == {"method": "answerCallbackQuery", "callback_query_id": "w1"}
    run(NS["handle_callback"](hc, {"id": "w2", "data": "wp:20261208:lp1", "message": {"chat": {"id": 5550001}, "message_id": 12}}, {}))
    assert ANSWERS[-1] == "wp:20261208:lp1" and TG[-2]["text"] == "Thank you." and TG[-2]["reply_markup"] == {"inline_keyboard": []}


def test_late_tap_says_closed():
    ROWS["5550001"] = "en"; TG.clear()
    run(subscriber_tap(hc, {"id": "w3", "data": "wa:20200101:y", "message": {"chat": {"id": 5550001}, "message_id": 12}}))
    assert TG[-2]["method"] == "editMessageText" and TG[-2]["text"] == "This question has closed.", TG
    assert TG[-2]["reply_markup"] == {"inline_keyboard": []}


def test_forwarded_tap_stores_nothing():
    ROWS.pop("5550099", None); TG.clear()
    run(subscriber_tap(hc, {"id": "w4", "data": "wa:20261208:y", "message": {"chat": {"id": 5550099}, "message_id": 4}}))
    assert [t["method"] for t in TG] == ["editMessageText", "answerCallbackQuery"], TG   # the buttons go; nothing is sent
    assert TG[0]["text"] == "This question has closed." and TG[0]["reply_markup"] == {"inline_keyboard": []}
    assert "5550099" not in ROWS


for _name, _fn in list(globals().items()):
    if _name.startswith("test_"):
        _fn()
ROWS["5550001"] = "en"

# A stranger's picture on a community node: no reply, nothing logged about the chat.
TG.clear()
assert run(NS["keep_picture"](hc, {"photo": [{"file_id": "x", "width": 1, "height": 1}]}, "5550001")) is False
assert TG == []

assert all("5550001" not in r for r in LOGS), ("no chat id in the log", LOGS)
assert all("5550001" not in url for url in ROUTE_URLS), "no chat id in a URL"
assert all(u == "http://app:8080/subscribers" + r.split("/subscribers", 1)[1] for u, r in zip(ROUTE_URLS, ROUTES))


# ---- main()'s branch, one fake update each ----
class _Stop(BaseException):
    pass


class TelegramError(Exception):
    pass


def drive(kind, update):
    """main() with one update, then out of the loop."""
    NS["KIND"] = kind
    got = [{"result": [dict(update, update_id=1)]}]

    async def tg(method, **kw):
        if method == "getUpdates":
            if not got:
                raise _Stop
            return got.pop()
        return await _telegram(method, **kw)

    async def sleep(_s):
        return None

    @asynccontextmanager
    async def session(_hc):
        yield object(), []

    async def nothing(*a, **kw):
        return False

    NS.update({"telegram": tg, "TOKEN": "t", "NODE": "n", "NAME": "a", "RUNGS": [], "TG_TOKEN": lambda: "tok",
               "httpx": types.SimpleNamespace(AsyncClient=lambda **kw: hc),
               "asyncio": types.SimpleNamespace(create_task=lambda c: c.close(), sleep=sleep),
               "refresh_ladder": nothing, "node_session": session, "announce_buttons": nothing,
               "relay_offer": nothing, "_keep_alert_note": nothing, "note_pending": lambda *a: None,
               "act_command": nothing, "TelegramError": TelegramError})
    TG.clear(); ROUTES.clear(); LOGS.clear()
    try:
        run(NS["main"]())
    except _Stop:
        pass


def text(chat, words, kind="private", code=None):
    frm = {"first_name": "X"} | ({"language_code": code} if code else {})
    return {"message": {"chat": {"id": int(chat), "type": kind}, "text": words, "from": frm}}


ROWS.clear()
drive("community", text("5550002", "hello"))
assert ROUTES == ["/subscribers/card", "/subscribers/start"] and TG[-1]["text"] == "card en", (ROUTES, TG)
assert all("5550002" not in r for r in LOGS), LOGS
assert any("answering subscribers and 1 keeper chat(s)" in r for r in LOGS) and all("42" not in r for r in LOGS), \
    "the startup line on a community node names no chat"
NS["CHATS"] = lambda: set()                 # a community node with a token and no keeper chat still answers subscribers
assert NS["tg_status"]() == "bot set, answering subscribers; no keeper chat (TELEGRAM_CHAT_IDS is empty)"
NS["KIND"] = "home"
assert "will not answer anyone" in NS["tg_status"](), "a private node with no chat answers nobody"
NS["CHATS"] = lambda: {"42"}

drive("home", text("5550003", "hello"))
assert ROUTES == [] and TG[-1]["text"].startswith("This node answers its household only."), TG
assert any("message from chat 5550003 ignored" in r for r in LOGS), "a private node keeps today's lines"
assert any("['42']" in r for r in LOGS), "a private node's startup line keeps its list"

drive("community", text("42", "/feeds"))
assert ROUTES[0] == "/subscribers/card" and ASKED == [], ROUTES

drive("community", text("42", "/feeds@planetai_bot"))
assert ROUTES[0] == "/subscribers/card", "a command addressed to the bot in a group"

# ---- the page opens from the bot (Task 6) ----
PB, MB, WORDS_ = NS["page_button"], NS["menu_button"], NS["PAGE_WORDS"]
assert PB("", "en", False) is None and PB("http://x", "en", False) is None and PB("ftp://x", "id", True) is None
b_ = PB("https://n.ts.net:8443/", "id", True)
assert b_ == {"inline_keyboard": [[{"text": WORDS_["id"]["change"], "web_app": {"url": "https://n.ts.net:8443/tg/"}}]]}, b_
assert WORDS_["id"]["change"] != "Change your feeds" and WORDS_["id"]["pick"] != "Pick your feeds"
assert PB("https://n", "en", True)["inline_keyboard"][0][0]["text"] == "Change your feeds"
assert PB("https://n", "en", False)["inline_keyboard"][0][0] == {"text": "Pick your feeds", "web_app": {"url": "https://n/tg/"}}
assert PB("https://n", "xx", False)["inline_keyboard"][0][0]["text"] == "Pick your feeds", "an unknown language reads as English"
assert MB("https://n", True) == {"type": "web_app", "text": "Feeds", "web_app": {"url": "https://n/tg/"}}
assert MB("https://n", False) == {"type": "commands"} and MB("", True) == {"type": "commands"}
assert MB("http://n", True) == {"type": "commands"}

CONF["PUBLIC_URL"] = "https://n.ts.net:8443"
ROWS.clear(); TG.clear(); ROUTES.clear()
run(subscriber_message(hc, "5550010", "/start", "private"))          # a stranger, private chat, page configured
assert ROUTES == ["/subscribers/card", "/subscribers/start"] and "5550010" not in ROWS, ROUTES
assert len(TG) == 1 and TG[0]["reply_markup"] == PB("https://n.ts.net:8443", "en", False), TG
assert "web_app" in TG[0]["reply_markup"]["inline_keyboard"][0][0] and TG[0]["text"].startswith("Ungasan\n"), TG[0]
run(subscriber_message(hc, "5550010", "hello", "private", language_code="id-ID"))     # no row: Telegram's language
assert TG[-1]["reply_markup"] == PB("https://n.ts.net:8443", "id", False) and TG[-1]["text"] == NS["page_hello"]("Ungasan", "id")
assert "5550010" not in ROWS
run(subscriber_message(hc, "5550010", "/feeds", "private", language_code="fr"))
assert TG[-1]["reply_markup"]["inline_keyboard"][0][0]["text"] == "Pick your feeds"
ROWS["5550010"] = "id"                                                 # a subscriber: their language, "Change"
ROUTES.clear()
run(subscriber_message(hc, "5550010", "/feeds", "private", language_code="en"))
assert ROUTES == ["/subscribers/card"], "a subscriber needs no start"
assert TG[-1]["reply_markup"] == PB("https://n.ts.net:8443", "id", True) and TG[-1]["text"] == NS["page_hello"]("Ungasan", "id")
# Everything else is as before, with the page configured.
run(subscriber_message(hc, "5550010", "what is the air like?", "private"))
assert TG[-1]["text"] == OTHER["id"] and "reply_markup" not in TG[-1], TG[-1]
for cmd in ("/now", "/week"):
    run(subscriber_message(hc, "5550010", cmd, "private"))
    assert ROUTES[-1] == "/subscribers/" + cmd[1:] and TG[-1]["text"] == cmd[1:] + " text"
run(subscriber_message(hc, "5550010", "/stop", "private"))
assert ROUTES[-1] == "/subscribers/stop" and TG[-1]["text"] == "stopped"
# A group keeps the card: Telegram allows a web_app button in private chats only.
for kind in ("group", "supergroup", "channel"):
    run(subscriber_message(hc, "-100777", "/start", kind))
    assert TG[-1]["reply_markup"] == {"inline_keyboard": [[{"text": "Air", "callback_data": "fd:air"}]]} and TG[-1]["text"] == "card en", (kind, TG[-1])
# No page, or not https: the card.
for url in ("", "http://n.ts.net"):
    CONF["PUBLIC_URL"] = url
    run(subscriber_message(hc, "5550011", "/start", "private"))
    assert TG[-1]["text"] == "card en" and "web_app" not in str(TG[-1]), (url, TG[-1])
CONF["PUBLIC_URL"] = "https://n.ts.net:8443"

# main() passes the chat's type and the sender's language to the bot.
ROWS.clear()
drive("community", text("5550012", "/start"))
assert TG[-1]["reply_markup"] == PB("https://n.ts.net:8443", "en", False), TG
drive("community", text("5550012", "/start", code="id"))
assert TG[-1]["reply_markup"] == PB("https://n.ts.net:8443", "id", False), TG
drive("community", text("-1005550013", "/start", kind="supergroup"))
assert "web_app" not in str(TG[-1]) and TG[-1]["text"] == "card en", TG
drive("community", text("42", "/feeds"))                                # a keeper's own private chat
assert TG[-1]["reply_markup"] == PB("https://n.ts.net:8443", "en", False), TG
assert all(c not in r for r in LOGS for c in ("5550012", "5550013")), ("no chat id in the log", LOGS)

# The menu button: set with the dict, no chat_id, once, and again only when it changes; a failure never raises.
SENT, BOOM = [], []


async def tg_menu(method, **kw):
    if BOOM:
        raise RuntimeError("boom 5550014 secret-token")
    SENT.append((method, kw))
    return {}


NS["telegram"] = tg_menu
sync = NS["sync_menu_button"]
NS["KIND"] = "community"; LOGS.clear()
run(sync())
assert SENT == [("setChatMenuButton", {"menu_button": MB("https://n.ts.net:8443", True)})], SENT
run(sync()); run(sync())
assert len(SENT) == 1, "unchanged: not sent again"
CONF["PUBLIC_URL"] = "https://other.example"
run(sync())
assert len(SENT) == 2 and SENT[-1][1]["menu_button"]["web_app"]["url"] == "https://other.example/tg/" and "chat_id" not in SENT[-1][1]
CONF["PUBLIC_URL"] = ""
run(sync())
assert SENT[-1][1] == {"menu_button": {"type": "commands"}}
CONF["PUBLIC_URL"] = "https://n.ts.net:8443"
BOOM.append(1)
run(sync())                                                            # fails: logged by type only, no raise
assert any("RuntimeError" in r for r in LOGS) and all("5550014" not in r and "secret-token" not in r for r in LOGS), LOGS
BOOM.clear()
run(sync())                                                            # not recorded as sent, so it is tried again
assert SENT[-1][1]["menu_button"]["type"] == "web_app"
NS["KIND"] = "home"
run(sync())
assert SENT[-1][1] == {"menu_button": {"type": "commands"}}, "a private node has no page"
_src = (ROOT / "app" / "agent_loop.py").read_text()
assert "sync_menu_button" in ast.get_source_segment(_src, next(
    n for n in ast.parse(_src).body if isinstance(n, ast.AsyncFunctionDef) and n.name == "refresh_ladder")), \
    "the 60 s refresh re-evaluates the menu button"

# One pass of the refresh loop with the node's settings read failing (an app restart): the menu button is left as it
# is, because cfg() would answer from the environment and flap it to `commands` for a minute. A good read syncs it.
import types  # noqa: E402


class _Stop(BaseException):
    pass


async def _stop_sleep(_):
    raise _Stop


def _refresh_pass(settings_reply):
    calls = []

    class _H:
        async def get(self, url, **kw):
            if url.endswith("/health"):
                return types.SimpleNamespace(json=lambda: {"kind": "community"})
            if isinstance(settings_reply, Exception):
                raise settings_reply
            return settings_reply

    async def _sync():
        calls.append(1)
    ns = {"asyncio": types.SimpleNamespace(sleep=_stop_sleep), "httpx": types.SimpleNamespace(AsyncClient=object),
          "node_url": lambda p: "http://app" + p, "KIND": "community", "RUNGS": [], "CFG": {}, "_SKIPS": {}, "ladder": lambda c: [],
          "log": log, "MCP_URL": "http://app:8080/mcp", "sync_menu_button": _sync}
    _lift("agent_loop.py", {"refresh_ladder"}, ns)
    try:
        run(ns["refresh_ladder"](_H()))
    except _Stop:
        pass
    return calls


good = types.SimpleNamespace(status_code=200, json=lambda: {"PUBLIC_URL": "https://n.ts.net:8443"})
assert _refresh_pass(good) == [1], "a good read syncs the button"
assert _refresh_pass(types.SimpleNamespace(status_code=502, json=lambda: {})) == [], "a bad status leaves the button alone"
assert _refresh_pass(ConnectionError("restarting")) == [], "an unreachable app leaves the button alone"
assert _refresh_pass(types.SimpleNamespace(status_code=200, json=lambda: 1 / 0)) == [], "an answer that is not JSON leaves it alone"

print("anyone can subscribe to a community node's feeds; no model, no chat id in the log or a URL")
