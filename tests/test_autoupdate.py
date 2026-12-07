"""A node asks its host to update itself, and says how the run went (app/autoupdate.py).

why_not() is the whole rule for when to ask: AUTO_UPDATE on, a tarball install, a release first seen five days ago,
the 04:00 hour, no failed try of that version, no recent alert, nothing running. tick() runs it every hour from
check_release() and writes out/requests/update.json; report() tells the keeper once how a finished run went.

    PYTHONPATH=app python3 tests/test_autoupdate.py
"""
import json
import os
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

T = Path(tempfile.mkdtemp())
os.environ.update(PACK_OUT=str(T / "out"), NODE_VERSION="v0.94.0", DATABASE_URL="postgresql://unused/never-connected",
                  ADMIN_TOKEN="admin-tok", PLANETAI_GET="https://channel.example/get/", BACKUP_DIR="/Volumes/nas/planetai", NODE_LAT="-8.8", NODE_LON="115.1")

import settings  # noqa: E402
ROWS = {"AUTO_UPDATE": "on", "UPDATE_CHECK": "on", "ALERT_LOCALE": "en"}
settings._cache = {"at": time.time() + 1e9, "rows": ROWS}

import autoupdate as au  # noqa: E402

# One fixed instant for every "now" the module reads, so a date the tests name (waiting until 2026-12-14) does not
# change with the real clock.
FIXED = datetime(2026, 12, 8, 2, 0, tzinfo=timezone.utc)
class FrozenDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED if tz is None else FIXED.astimezone(tz)
au.datetime = FrozenDatetime
def now_utc():
    return FIXED

fails = []
def check(ok, why):
    if not ok:
        fails.append(why)

NOW = datetime(2026, 12, 20, 4, 10, tzinfo=timezone.utc)
BASE = dict(release={"latest": "v0.94.1", "current": "v0.94.0", "newer": True}, auto="on", check="on",
            facts={"install": "tarball"}, seen_at=NOW - timedelta(days=6), now_utc=NOW, local_hour=4,
            failed=set(), recent_alert=False, busy=False)
def why(**kw):
    return au.why_not(**{**BASE, **kw})

check(why() is None, f"the base case should ask now: {why()}")
check(why(auto="off") == "off", "AUTO_UPDATE off")
check(why(check="off") == "check off", "UPDATE_CHECK off")
check(why(facts={"install": "git"}) == "git checkout", "a git checkout")
check(why(facts={}) == "git checkout", "unknown install counts as not a tarball")
check(why(release={**BASE["release"], "newer": False}) == "no newer release", "nothing newer")
w = why(seen_at=NOW - timedelta(days=4, hours=23))
due = "2026-12-21"  # seen 05:10 on the 15th: due 05:10 on the 20th, so the first 04:00 slot is the 21st
check(w and w.startswith("waiting until") and due in w, f"4 d 23 h is not 5 days: {w}")
check((why(seen_at=None) or "").startswith("waiting until"), "never seen is waiting")
check(why(failed={"v0.94.1"}) == "failed before", "a failed version")
check(why(local_hour=3) == "not the hour" and why(local_hour=5) == "not the hour", "only the 04 hour")
check(why(recent_alert=True) == "an alert in the last 2 hours", "a recent alert")
check(why(busy=True) == "an update is running", "an update running")
print("  why_not: the base case asks, and each condition flipped says why not")

# ---------------------------------------------------------------- the fake database
class Store:
    rows = {}        # version -> told_at
    actions = []
    alert = False
class Cur:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def execute(self, sql, args=()):
        self.got = None
        if "INSERT INTO release_notices" in sql:
            v = args[0]
            if v not in Store.rows:
                Store.rows[v] = now_utc()
                self.got = (v,)
        elif "SELECT told_at FROM release_notices" in sql:
            self.got = (Store.rows[args[0]],) if args[0] in Store.rows else None
        elif "FROM alerts" in sql:
            self.got = (1,) if Store.alert else None
        elif "INSERT INTO actions" in sql:
            Store.actions.append(args)
    def fetchone(self): return self.got
class Con:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def cursor(self): return Cur()

SENT, QUIET, HOUR, STATE = [], [False], [4], {}
au.bind(db=lambda: Con(), notify=lambda level, text: SENT.append((level, text)),
        quiet=lambda level: QUIET[0], hour=lambda: HOUR[0], state=STATE)

def clean():
    for p in (au.REQUEST, au.STATUS, au.FAILED, au.HOST):
        p.unlink(missing_ok=True)
    Store.rows.clear(); Store.actions.clear(); Store.alert = False
    SENT.clear(); QUIET[0] = False; HOUR[0] = 4; STATE.clear()
def host(install="tarball"):
    au.REQUESTS.mkdir(parents=True, exist_ok=True)
    au.HOST.write_text(json.dumps({"install": install, "update_line": True, "at": 1}))
def release(latest):
    r = {"latest": latest, "current": "v0.94.0", "newer": True}
    STATE["release"] = r
    return r
def seen(v, days):
    Store.rows["seen:" + v] = now_utc() - timedelta(days=days)

# ---- tick asks when the rule says so
clean(); host(); seen("v0.94.1", 6)
au.tick(release("v0.94.1"))
req = json.loads(au.REQUEST.read_text()) if au.REQUEST.exists() else {}
check(req.get("version") == "v0.94.1" and req.get("actor") == "auto", f"tick should ask for v0.94.1: {req}")
a = STATE["release"].get("auto", {})
check(a.get("on") is True and a.get("why") is None and a.get("install") == "tarball" and a.get("last") is None, f"auto state: {a}")

# ---- the first sighting is written, and kept by the next hour
clean(); host()
au.tick(release("v0.94.1"))
first = Store.rows.get("seen:v0.94.1")
check(first is not None and not au.REQUEST.exists(), "a first sighting is written and asks nothing")
check((STATE["release"]["auto"]["why"] or "").startswith("waiting until") and STATE["release"]["auto"]["from"], "waiting, with a date")
au.tick(release("v0.94.1"))
check(Store.rows["seen:v0.94.1"] == first, "a second hour keeps the first sighting's time")

# ---- a newer release arrives mid-wait: the node waits for it its own days and never asks for the older one
clean(); host(); seen("v0.94.0", 6)
au.tick(release("v0.94.1"))
check(not au.REQUEST.exists(), "v0.94.1 is new: nothing asked, and never for v0.94.0")
check((STATE["release"]["auto"]["why"] or "").startswith("waiting until"), f"waits its own days: {STATE['release']['auto']}")

# ---- the date named is the local date of the first 04:00 slot: seen 23:00 UTC on 7 Dec, a node at +8
from zoneinfo import ZoneInfo  # noqa: E402
bali = lambda dt: dt.astimezone(ZoneInfo("Asia/Makassar"))
seen_utc = datetime(2026, 12, 7, 23, 0, tzinfo=timezone.utc)
check(au.due_date(seen_utc, bali) == "2026-12-14", f"Bali date: {au.due_date(seen_utc, bali)}")
check(au.due_date(seen_utc) == "2026-12-13", "on UTC's own clock it is the 13th")
check(au.due_date(datetime(2026, 12, 7, 18, 30, tzinfo=timezone.utc), bali) == "2026-12-13", "02:30 local waits for that day's 04:00")
au.bind(db=lambda: Con(), notify=lambda level, text: SENT.append((level, text)), quiet=lambda level: QUIET[0],
        hour=lambda: HOUR[0], state=STATE, to_local=bali)
clean(); host(); Store.rows["seen:v0.94.1"] = seen_utc
au.tick(release("v0.94.1"))
check(STATE["release"]["auto"]["from"] == "2026-12-14" and STATE["release"]["auto"]["why"] == "waiting until 2026-12-14",
      f"tick names the local date: {STATE['release']['auto']}")
au.bind(db=lambda: Con(), notify=lambda level, text: SENT.append((level, text)), quiet=lambda level: QUIET[0],
        hour=lambda: HOUR[0], state=STATE)

# ---- the date is the first 04:00 slot at or after seen + 5 days, and the decision agrees with it
at = lambda h, m, d=7: datetime(2026, 12, d, h, m, tzinfo=timezone.utc) - timedelta(days=5)   # seen_at, so that +5 d is d h:m
check(au.due_date(at(4, 30, 20)) == "2026-12-21", "due 04:30 means the next day's 04:00")
check(au.due_date(at(4, 0, 20)) == "2026-12-20", "due exactly 04:00:00 means that day")
check(au.due_date(at(3, 59, 20)) == "2026-12-20", "due 03:59 means that day")
d20 = at(4, 30, 20)
check(why(seen_at=d20, now_utc=datetime(2026, 12, 20, 4, 40, tzinfo=timezone.utc)) == "waiting until 2026-12-21", "04:40 on the due time's own day still waits")
check(why(seen_at=d20, now_utc=datetime(2026, 12, 21, 4, 40, tzinfo=timezone.utc)) is None, "ready on the due date's 04 hour")
check(why(seen_at=at(4, 0, 20), now_utc=datetime(2026, 12, 20, 4, 40, tzinfo=timezone.utc)) is None, "due at 04:00:00 is ready that day")
check(why(seen_at=at(4, 0, 20), now_utc=datetime(2026, 12, 19, 4, 40, tzinfo=timezone.utc)) == "waiting until 2026-12-20", "the day before waits")

# ---- off, a git checkout and no release asks nothing
clean(); host(); seen("v0.94.1", 6); ROWS["AUTO_UPDATE"] = "off"
au.tick(release("v0.94.1"))
check(not au.REQUEST.exists() and STATE["release"]["auto"]["why"] == "off" and STATE["release"]["auto"]["on"] is False, "off asks nothing")
check("seen:v0.94.1" in Store.rows, "the sighting is written with AUTO_UPDATE off")
ROWS["AUTO_UPDATE"] = "on"
clean(); host("git"); seen("v0.94.1", 6)
au.tick(release("v0.94.1"))
check(not au.REQUEST.exists() and STATE["release"]["auto"]["why"] == "git checkout", "a git checkout asks nothing")
clean(); host(); seen("v0.94.1", 6); Store.alert = True
au.tick(release("v0.94.1"))
check(not au.REQUEST.exists() and "alert" in STATE["release"]["auto"]["why"], "a recent alert holds it")
clean(); host(); seen("v0.94.1", 6); HOUR[0] = 9
au.tick(release("v0.94.1"))
check(not au.REQUEST.exists() and STATE["release"]["auto"]["why"] == "not the hour", "the hour")
clean(); host(); seen("v0.94.1", 6); au.REQUESTS.mkdir(parents=True, exist_ok=True); au.FAILED.write_text("v0.94.1\n")
au.tick(release("v0.94.1"))
check(not au.REQUEST.exists() and STATE["release"]["auto"]["why"] == "failed before", "a failed version is not asked again")
clean(); host(); seen("v0.94.1", 6)
r = {"latest": "v0.94.0", "current": "v0.94.0", "newer": False}; STATE["release"] = r
au.tick(r)
check(not au.REQUEST.exists() and r["auto"]["why"] == "no newer release", "nothing newer, nothing asked")
print("  tick asks once the rule allows it, and keeps the reason in state")

# ---- the app restarts while an update runs: no second request
clean(); host(); seen("v0.94.1", 6)
au.STATUS.write_text(json.dumps({"state": "running", "version": "v0.94.1", "actor": "auto", "t": int(time.time()) - 60}))
check(au.busy(), "a run from a minute ago is busy")
au.tick(release("v0.94.1"))
check(not au.REQUEST.exists() and STATE["release"]["auto"]["why"] == "an update is running", "no second request while one runs")
au.STATUS.write_text(json.dumps({"state": "running", "version": "v0.94.1", "actor": "auto", "t": int(time.time()) - 4000}))
check(not au.busy(), "a run from 4000 s ago is dead")
au.STATUS.unlink()
au.REQUEST.write_text("{}")
check(au.busy(), "a request waiting is busy")
print("  a running update, or a request waiting, stops a second request")

# ---- ask
clean()
au.ask("v0.94.1", "auto")
j = json.loads(au.REQUEST.read_text())
check(set(j) == {"version", "actor", "at"} and j["version"] == "v0.94.1" and j["actor"] == "auto", f"the request: {j}")
check(not list(au.REQUESTS.glob("*.tmp")), "no temp file left")
print("  ask writes version, actor and at")

# ---- report
def status(state, **kw):
    au.REQUESTS.mkdir(parents=True, exist_ok=True)
    au.STATUS.write_text(json.dumps({"state": state, "version": "v0.94.1", "actor": "auto", "line": "migrate failed", "t": 1234, **kw}))
clean(); au.report()
check(not SENT, "no status, nothing said")
status("running"); au.report()
check(not SENT and not Store.rows, "a running status says nothing")
status("done"); au.report(); au.report()
check(len(SENT) == 1 and SENT[0][0] == "info" and "v0.94.1" in SENT[0][1], f"done is said once, at info: {SENT}")
check(len(Store.actions) == 1 and Store.actions[0][0] == "auto" and "done" in Store.actions[0][1], f"an actions row: {Store.actions}")
check("told:v0.94.1:1234" in Store.rows, "the lock row")
clean(); status("done"); QUIET[0] = True; au.report()
check(not SENT and not Store.rows and not Store.actions, "quiet hours hold done, and the lock is not written")
QUIET[0] = False; au.report()
check(len(SENT) == 1, "said after quiet hours")
clean(); status("failed"); au.FAILED.write_text("v0.94.1\n"); au.report(); au.report()
check(len(SENT) == 1 and SENT[0][0] == "warn" and "migrate failed" in SENT[0][1] and "/Volumes/nas/planetai" in SENT[0][1], f"failed is said once, at warn, and names where BACKUP_DIR is: {SENT}")
check(len(Store.actions) == 1 and "failed" in Store.actions[0][1], "a failed actions row")
clean(); status("failed"); au.FAILED.write_text("v0.94.1\n"); os.environ.pop("BACKUP_DIR"); au.report()
check(len(SENT) == 1 and "backups folder in the node's folder" in SENT[0][1], f"no BACKUP_DIR: the words stay: {SENT}")
clean(); status("failed"); au.FAILED.write_text("v0.94.1\n"); os.environ["BACKUP_DIR"] = "./backups"; au.report()
check(len(SENT) == 1 and "backups folder in the node's folder" in SENT[0][1], f"the default BACKUP_DIR keeps the words: {SENT}")
os.environ["BACKUP_DIR"] = "/Volumes/nas/planetai"
clean(); status("refused", line="the release changed"); au.report(); au.report()
check(not SENT and not Store.actions and "told:v0.94.1:1234" in Store.rows, "a refusal says nothing, writes no actions row, and is locked")
Store.rows.clear(); au.FAILED.write_text("v0.94.1\n"); au.report()
check(not SENT and not Store.actions and "told:v0.94.1:1234" in Store.rows, "a refusal of a version that failed before is still a refusal, not a failure")
clean(); status("refused"); QUIET[0] = True; au.report()
check("told:v0.94.1:1234" in Store.rows and not SENT, "a refusal is locked even in quiet hours: it sends nothing, so nothing waits")
clean(); status("refused"); check(not au.busy(), "a refused status is not a run in progress")
au.STATUS.write_text(json.dumps({"state": "refused", "version": "v0.94.1", "actor": "auto", "line": "x", "t": int(time.time())}))
host(); seen("v0.94.1", 6); au.tick(release("v0.94.1"))
check(au.REQUEST.exists(), "after a refusal the node asks again the next time the rule allows it")
clean(); status("failed"); au.report()
check(len(SENT) == 1 and SENT[0][0] == "warn", f"a failed status is a real failure: {SENT}")
clean(); status("failed"); au.FAILED.write_text("v0.94.1\n"); QUIET[0] = False
ROWS["ALERT_LOCALE"] = "es"; au.report(); ROWS["ALERT_LOCALE"] = "en"
check(len(SENT) == 1 and "migrate failed" in SENT[0][1] and "/Volumes/nas/planetai" in SENT[0][1], f"Spanish words: {SENT}")
check("copias" in au.UPDATE_WORDS["es"]["failed"] or "{backups}" in au.UPDATE_WORDS["es"]["failed"], "es names the backup place")
os.environ.pop("BACKUP_DIR")
clean(); status("failed"); au.FAILED.write_text("v0.94.1\n"); ROWS["ALERT_LOCALE"] = "es"; au.report(); ROWS["ALERT_LOCALE"] = "en"
check(len(SENT) == 1 and "copias" in SENT[0][1], f"Spanish words with no BACKUP_DIR: {SENT}")
os.environ["BACKUP_DIR"] = "/Volumes/nas/planetai"
print("  report says a finished run once, holds it in quiet hours, and locks a refusal silently")

# ---- words
KEYS = dict(latest="v1", here="v0", line="x", backups="b", date="2026-01-01")
check(set(au.UPDATE_WORDS) == {"en", "es", "id"}, "three locales")
for loc, w in au.UPDATE_WORDS.items():
    check(set(w) == {"done", "failed", "will"}, f"{loc} has done, failed, will")
    for k, text in w.items():
        try:
            text.format(**KEYS)
        except (KeyError, IndexError) as e:
            check(False, f"{loc}.{k} formats with other keys: {e}")
        import string
        got = {f for _, f, _, _ in string.Formatter().parse(text) if f}
        want = {f for _, f, _, _ in string.Formatter().parse(au.UPDATE_WORDS["en"][k]) if f}
        check(got == want, f"{loc}.{k} uses {got}, en uses {want}")
print("  every locale has done, failed and will with the same keys")

# ---- the routes: POST /update and GET /update/status, and /health's release.auto
try:
    from fastapi.testclient import TestClient
except ImportError:
    TestClient = None
    print("  route checks skipped (pip install -r app/requirements.txt)")
if TestClient:
    import main  # noqa: E402
    main.db = lambda: Con()
    au.bind(db=lambda: Con(), notify=lambda level, text: SENT.append((level, text)),
            quiet=lambda level: QUIET[0], hour=lambda: HOUR[0], state=main.state)
    c = TestClient(main.app)
    H = {"Authorization": "Bearer admin-tok"}
    def newer(latest="v0.94.1", newer=True):
        main.state["release"] = {"latest": latest, "current": "v0.94.0", "newer": newer, "asked": 5}
    clean(); main.state.pop("release", None); host(); newer()
    for r in (c.post("/update", json={}), c.get("/update/status"),
              c.post("/update", json={}, headers={"Authorization": "Bearer wrong"}),
              c.get("/update/status", headers={"Authorization": "Bearer wrong"})):
        check(r.status_code in (401, 403), f"no token or a wrong one: {r.status_code}")
    check(not au.REQUEST.exists(), "a refused call writes nothing")
    r = c.post("/update", json={}, headers={**H, "X-Agent": "claude"})
    check(r.status_code == 403 and not au.REQUEST.exists(), f"an agent is refused: {r.status_code}")
    host("git")
    r = c.post("/update", json={}, headers=H)
    check(r.status_code == 409 and "git checkout" in r.json()["detail"] and "planetai update" in r.json()["detail"], f"git: {r.text}")
    host(); newer(newer=False)
    check(c.post("/update", json={}, headers=H).status_code == 409, "not newer is 409")
    main.state.pop("release")
    check(c.post("/update", json={}, headers=H).status_code == 409, "no release known is 409")
    newer(); au.STATUS.write_text(json.dumps({"state": "running", "version": "v0.94.1", "actor": "gui", "t": time.time()}))
    r = c.post("/update", json={}, headers=H)
    check(r.status_code == 409 and "v0.94.1" in r.json()["detail"] and not au.REQUEST.exists(), f"busy names the version: {r.text}")
    au.STATUS.unlink(); Store.actions.clear()
    r = c.post("/update", json={}, headers=H)
    j = json.loads(au.REQUEST.read_text()) if au.REQUEST.exists() else {}
    check(r.status_code == 200 and r.json() == {"state": "waiting", "version": "v0.94.1"}, f"happy path: {r.status_code} {r.text}")
    check(j.get("actor") == "gui" and j.get("version") == "v0.94.1", f"the request: {j}")
    check(Store.actions == [("update asked: v0.94.1",)], f"the actions row: {Store.actions}")
    check(c.post("/update", json={}, headers=H).status_code == 409, "a second press while it waits is 409")
    j = c.get("/update/status", headers=H).json()
    check(j["state"] == "waiting" and j["version"] == "v0.94.1" and j["actor"] == "gui" and j["stuck"] is False, f"waiting: {j}")
    old = time.time() - 200
    os.utime(au.REQUEST, (old, old))
    j = c.get("/update/status", headers=H).json()
    check(j["state"] == "waiting" and j["stuck"] is True, f"a request 200 s old is stuck: {j}")
    clean()
    check(c.get("/update/status", headers=H).json() == {"state": "idle", "stuck": False}, "nothing asked, nothing run: idle")
    au.REQUESTS.mkdir(parents=True, exist_ok=True)
    au.STATUS.write_text(json.dumps({"state": "done", "version": "v0.94.1", "actor": "gui", "line": "ok", "t": 9}))
    j = c.get("/update/status", headers=H).json()
    check(j["state"] == "done" and j["version"] == "v0.94.1" and j["stuck"] is False, f"the host's status is passed on: {j}")
    # AUTO_UPDATE is saved only by the person's own front-ends: a call that names any other agent is refused, nothing saved
    saved = {}
    settings.set = lambda k, v: saved.__setitem__(k, v)
    for who in ("agent", "claude", "kitchen-claude", "doors-fake"):
        saved.clear()
        r = c.put("/settings", json={"AUTO_UPDATE": "on"}, headers={**H, "X-Agent": who})
        check(r.status_code == 403 and not saved, f"X-Agent {who} cannot save AUTO_UPDATE: {r.status_code} {saved}")
    saved.clear()
    r = c.put("/settings", json={"MAP_TILES": "on", "AUTO_UPDATE": "on"}, headers={**H, "X-Agent": "agent"})
    check(r.status_code == 403 and not saved, f"one refused key saves nothing at all: {saved}")
    for who in ("doors", "dashboard", "planetai-cli", ""):
        saved.clear()
        r = c.put("/settings", json={"AUTO_UPDATE": "on"}, headers={**H, "X-Agent": who} if who else H)
        check(r.status_code == 200 and saved == {"AUTO_UPDATE": "on"}, f"X-Agent '{who}' saves it: {r.status_code} {saved}")
    saved.clear()
    r = c.put("/settings", json={"MAP_TILES": "on"}, headers={**H, "X-Agent": "agent"})
    check(r.status_code == 200 and saved == {"MAP_TILES": "on"}, f"an agent still saves other settings: {r.status_code}")
    check(c.put("/settings", json={"AUTO_UPDATE": "on"}).status_code in (401, 403), "no token, no save")
    import agent as agent_mod
    try:
        agent_mod.settings_set({"AUTO_UPDATE": "on"})
        check(False, "the MCP tool settings_set should refuse AUTO_UPDATE")
    except Exception as e:  # noqa: BLE001
        check("AUTO_UPDATE" in str(e) and "person" in str(e), f"the MCP tool says so plainly: {e}")
    # the channel is read without its trailing slash
    check(main.RELEASE_URL == "https://channel.example/get/VERSION", f"PLANETAI_GET loses a trailing /: {main.RELEASE_URL}")
    # /health: release.auto is whole, whatever tick left there
    clean(); host(); newer()
    au.tick(main.state["release"])
    a = c.get("/health").json()["release"]["auto"]
    check(a["on"] is True and a["install"] == "tarball" and a["last"] is None and a["why"].startswith("waiting until")
          and a["from"], f"/health release.auto: {a}")
    check(set(a) == {"on", "from", "why", "last", "install"}, f"the shape: {sorted(a)}")
    au.STATUS.write_text(json.dumps({"state": "failed", "version": "v0.94.1", "actor": "gui", "line": "/home/x: boom", "t": 7}))
    main.state["release"] = {"latest": "v0.94.1", "newer": True, "auto": {"on": True, "last": au._status()}}
    check(c.get("/health").json()["release"]["auto"]["last"] == {"state": "failed", "version": "v0.94.1", "t": 7, "actor": "gui"},
          "/health's last is state, version, t and actor only")
    check(c.get("/update/status", headers=H).json()["line"] == "/home/x: boom", "the admin status still carries the line")
    check(main.state["release"]["auto"]["last"]["line"], "state keeps the whole status")
    # a public reader is not told that an alert was raised: that one reason is "held" on /health, whole in state
    clean(); host(); seen("v0.94.1", 6); Store.alert = True; newer()
    au.tick(main.state["release"])
    check("alert" in main.state["release"]["auto"]["why"], "state keeps the whole reason")
    pub = c.get("/health").json()["release"]["auto"]
    check(pub["why"] == "held" and "alert" not in json.dumps(pub), f"/health says held, not why: {pub}")
    main.state["release"]["auto"]["why"] = "waiting until 2026-12-21"
    check(c.get("/health").json()["release"]["auto"]["why"] == "waiting until 2026-12-21", "other reasons are shown as they are")
    clean()
    main.state["release"] = {"latest": "v0.94.1", "newer": True, "asked": 5, "auto": {"why": "error"}}
    rel = c.get("/health").json()["release"]
    check(rel["auto"] == {"on": False, "from": None, "why": "error", "last": None, "install": None}, f"a tick error still gives the whole shape: {rel}")
    check(rel.get("asked") == 5, "asked stays")
    main.state["release"] = {"latest": "v0.94.1", "newer": True}
    a = c.get("/health").json()["release"]["auto"]
    check(a == {"on": False, "from": None, "why": None, "last": None, "install": None}, f"no auto at all: {a}")
    main.state.pop("release", None)
    check("release" not in c.get("/health").json(), "no release, no key")
    print("  POST /update and GET /update/status: token, agent, git, not newer, busy, happy path, stuck; /health's auto is whole")

if fails:
    print("FAIL")
    for f in fails:
        print("  -", f)
    raise SystemExit(1)
print("autoupdate: ok")
