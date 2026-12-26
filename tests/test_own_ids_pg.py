"""A node's own sensors, as a reader without a token meets them on every route, on a real Postgres.

A private node answers with a stand-in id, one per sensor and the same everywhere, and takes it back in a question.
A community node that shares lists its outdoor sensors under their own ids, whole, and leaves the indoor ones out.
The machine itself and a token read the ids as they are.

Run: RHO_PG_URL=postgresql://user:pass@127.0.0.1:5432/db PYTHONPATH=app PACKS_DIR=packs python3 tests/test_own_ids_pg.py
Every sensor, name and place here is made up. One transaction, rolled back at the end."""
import json
import logging
import os
import sys
import time

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - own ids on a real database skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)

from contextlib import asynccontextmanager, contextmanager  # noqa: E402
from datetime import timedelta  # noqa: E402

LAT, LON = -33.012345, -140.067891                     # open ocean; nobody lives there
os.environ.setdefault("DATABASE_URL", url)
os.environ.update(NODE_LAT=str(LAT), NODE_LON=str(LON), NODE_TZ="Asia/Makassar", ADMIN_TOKEN="zz-admin",
                  ACT_TOKEN="zz-act", RULES_PATH=os.path.join(os.path.dirname(__file__), "..", "config", "rules.yml"))
import psycopg  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402
from psycopg.types.json import Jsonb  # noqa: E402

import settings  # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {"SENSOR_SALT": "0" * 64}}
import cells  # noqa: E402
import db  # noqa: E402
import main  # noqa: E402

logging.disable(logging.INFO)
FAILS: list[str] = []


def check(what: str, ok, got="") -> None:
    if not ok:
        FAILS.append(f"{what}{f': {got}' if got != '' else ''}"[:220])


KIT, SELF, BARE, ROOM = "sc-990011", "zz-pod-7", "zz-pod-8", "sc-990022"
NEAR, KID = "sc-9900117", "sc-990033"                  # a neighbour whose id begins like the kit's; a child node's kit
LINK = "https://smartcitizen.me/kits/"
OUT, OWN = {KIT, SELF, BARE}, {KIT, SELF, BARE, ROOM}
#          id, source, name, room, kind, indoor, local, meta
SENSORS = [(KIT, "smartcitizen", "Zz gate kit", None, "sensor", False, True, {"url": LINK + "990011", "attribution": "Zz"}),
           (SELF, "zz-src", SELF, None, "sensor", False, True, {}),
           (BARE, "zz-src", None, None, "sensor", False, True, {}),
           (ROOM, "smartcitizen", "Zz habitación", "Zz habitación", "sensor", True, True, {"url": LINK + "990022"}),
           (KID, "smartcitizen", "Zz kid", None, "child", False, False, {"url": LINK + "990033"}),
           (NEAR, "smartcitizen", "Zz public", None, "sensor", False, False, {"url": LINK + "9900117"})]
con = psycopg.connect(url, row_factory=dict_row)
cur = con.cursor()


@contextmanager
def shared():
    """One request's connection: this transaction, and whatever the request set on it (a role, a limit) undone after."""
    with con.transaction(force_rollback=True):
        yield con


main.db = db.db = shared
cells.home(LAT, LON)
cur.execute("SELECT now() AS t")
NOW = cur.fetchone()["t"]
for sid, src, name, room, kind, indoor, local, meta in SENSORS:
    cur.execute("INSERT INTO sensors (sensor_id, source, name, room, lat, lon, kind, indoor, local, meta) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (sid, src, name, room, LAT, LON, kind, indoor, local, Jsonb(meta)))
    for h in range(30):
        for metric, v in (("pm25", 60 + h % 3), ("temp", 29 + h % 4), ("humidity", 70 + h % 5)):
            cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s,%s,%s,%s)",
                        (NOW - timedelta(hours=h, minutes=2), sid, metric, v))
for sid in (KIT, SELF, ROOM, NEAR):
    cur.execute("INSERT INTO alerts (ts, rule_id, sensor_id, level, text) VALUES (%s,'pm25-high',%s,'act',%s)",
                (NOW - timedelta(minutes=5), sid, f"The air at {sid} is thick, see {LINK}{sid[3:]}"))

stranger = TestClient(main.app, raise_server_exceptions=False)
keeper = TestClient(main.app, client=("127.0.0.1", 51000), raise_server_exceptions=False)
ADMIN, ACT = ({"Authorization": f"Bearer {t}"} for t in ("zz-admin", "zz-act"))


def node(kind: str, share: str = "open") -> None:
    """The node as another kind, or at another share level, with nothing kept from the one before."""
    os.environ.update(NODE_KIND=kind, SHARE_LEVEL=share)
    settings._cache["rows"].update(NODE_KIND=kind, SHARE_LEVEL=share)
    main._HOUSE.update(at=0.0, map=[], own={})
    main._INDOOR.update(at=0.0, ids=set(), names=set())


def ids(o) -> set:
    """Every sensor a body names as one: a `sensor_id`, and the keys of the `series` that /sparks keys by sensor."""
    if isinstance(o, list):
        return set().union(*(ids(x) for x in o)) if o else set()
    if not isinstance(o, dict):
        return set()
    got = {o["sensor_id"]} if isinstance(o.get("sensor_id"), str) else set()
    if set(o) == {"hours", "series"} and isinstance(o["series"], dict):
        got |= set(o["series"])
    return got.union(*(ids(v) for v in o.values()))


# the routes that list sensors, and the ones that carry a sensor some other way
LISTS = ("/sensors", "/stats", "/trust", "/alerts", "/readings?limit=1000", "/sparks", "/issues")
EXPORT = f"/export?day={(NOW - timedelta(days=1)).date()}"   # a whole day of readings, whatever the hour the suite runs at
OTHERS = ("/observations", "/issues/days", "/weekly", "/weekly?metric=pm25", EXPORT, "/nearby", "/energy", "/forecast", "/insights",
          "/layers", "/reach", "/rho", "/shape", "/series", "/effect", "/learned/place", "/nodes", "/cells", "/sources",
          "/report/latest", "/exports", "/offers", "/supply", "/health", "/presence", "/llms.txt", "/packs")
FULL = LISTS[:3] + LISTS[4:6]                           # every own outdoor sensor has something to show on these


def read(who, path: str, headers=None) -> str:
    r = who.get(path, headers=headers)
    if path in LISTS or path == EXPORT:
        check(f"{path} answers", r.status_code == 200, f"{r.status_code} {r.text[:90]}")
    return r.text if r.status_code == 200 else ""


# ---- a private node
node("private")
seen, aliases = {}, {}
for p in LISTS + OTHERS:
    text = seen[p] = read(stranger, p)
    for sid in sorted(OWN):
        check(f"private {p} holds no {sid}", sid not in text.replace(NEAR, ""))
        if sid[:3] == "sc-":
            check(f"private {p} links no kit {sid[3:]}", f"kits/{sid[3:]}" not in text.replace(LINK + "9900117", ""))
    check(f"private {p} names no room", "habitaci" not in text)
rows = json.loads(seen["/sensors"] or "[]")
stand = {i for i in ids(rows)} - {NEAR} - {i for i in ids(rows) if i.startswith("home-")}
check("private /sensors: one stand-in per own sensor", len(stand) == len(OWN), sorted(stand))
for p in LISTS:
    got = {i for i in ids(json.loads(seen[p] or "[]")) if i != NEAR and not i.startswith(("home-", "om-"))}
    check(f"private {p}: the stand-ins of /sensors", got and got <= stand, sorted(got - stand) or "none")
    if p in FULL:
        check(f"private {p}: all of them", got == stand, f"{len(got)} of {len(stand)}")
check("private: the neighbour keeps its id", all(NEAR in seen[p] for p in ("/sensors", "/stats", "/sparks")))
check("private: the neighbour keeps its link", LINK + "9900117" in seen["/issues"])
check("private: a home nearby stays one", "home-1/outdoor-1" in seen["/sensors"] and KID not in "".join(seen.values()))
main._HOUSE.update(at=0.0, map=[], own={})
check("private: the same stand-ins when they are read again", stand <= ids(stranger.get("/sensors").json()))
cur.execute("INSERT INTO sensors (sensor_id, source, name, kind, indoor, local) "
            "VALUES ('aa-first','zz-src','Aa','sensor',false,true)")
main._HOUSE.update(at=0.0, map=[], own={})
check("private: a new sensor changes nobody's stand-in", stand <= ids(stranger.get("/sensors").json()))
cur.execute("DELETE FROM sensors WHERE sensor_id = 'aa-first'")

# a question with a sensor in it: the stand-in is understood, the id is a sensor the node has never heard of
bare = next((r["sensor_id"] for r in rows if r["sensor_id"] in stand and r.get("name") is None), "?")
for path, key, extra in (("/readings", "sensor_id", "&limit=5"), ("/history", "sensor_id", "&metric=pm25"),
                         ("/weekly", "sensors", "&metric=pm25")):
    ask = lambda v: stranger.get(f"{path}?{key}={v}{extra}")  # noqa: E731
    known, real, unknown = ask(bare), ask(BARE), ask("zz-nothing")
    check(f"private {path}: the stand-in is answered", known.status_code == 200 and "null" != known.text and
          known.text != unknown.text, f"{known.status_code} {known.text[:80]}")
    check(f"private {path}: the id is answered as an unknown one",
          (real.status_code, real.text) == (unknown.status_code, unknown.text), f"{real.status_code} {real.text[:80]}")
    check(f"private {path}: the neighbour is still found", ask(NEAR).status_code == 200)
check("private /history: the stand-in's own readings", len(stranger.get(
    f"/history?sensor_id={bare}&metric=pm25").json()) == len(keeper.get(f"/history?sensor_id={BARE}&metric=pm25").json()))
two = stranger.get(f"/weekly?metric=pm25&sensors={bare},{NEAR}")
check("private /weekly: two sensors in one question", two.status_code == 200 and bare in two.text and BARE not in two.text,
      f"{two.status_code} {two.text[:80]}")

# the household reads what it always read
for who, name, head in ((keeper, "the machine", None), (stranger, "the admin token", ADMIN), (stranger, "the act token", ACT)):
    for p in FULL:
        check(f"private {p} for {name}: the real ids", OWN <= ids(json.loads(read(who, p, head) or "[]")))

# the assistant answers in a stream of its own: what it is told, and what a tool tells it, goes through its scrub
import agent_loop  # noqa: E402
import ask as pane  # noqa: E402

heard = {}
kept = (pane.rungs, agent_loop.node_session, agent_loop.pane)


@asynccontextmanager
async def session(hc, url, keep):
    yield None, []


async def answer(messages, system, tools, call, scrub, rungs):
    heard.update(system=system, scrub=scrub)
    yield "done", {}


pane.rungs = lambda: [type("R", (), {"name": "local", "model": "m", "leaves": False})()]
agent_loop.node_session, agent_loop.pane = session, answer
QUIET = "zz-pod-9"                                      # one of the node's own that has sent nothing, so no station shows it
cur.execute("INSERT INTO sensors (sensor_id, source, lat, lon, kind, indoor, local) VALUES (%s,'zz-src',%s,%s,'sensor',FALSE,TRUE)", (QUIET, LAT, LON))
main._sensors_changed()
r = stranger.post("/ask", json={"messages": [{"role": "user", "content": "how is the air?"}]})
check("private /ask answers", r.status_code == 200 and heard, f"{r.status_code} {r.text[:90]}")
told = heard.get("system", "") + (heard["scrub"](json.dumps({"said": f"{BARE}, {QUIET} and {KIT}, {LINK}990011", BARE: 1})) if heard else "")
for sid in sorted(OWN | {QUIET}):
    check(f"private /ask: the model is told no {sid}", sid not in told)
check("private /ask: the model is given no kit link", LINK + "990011" not in told)
cur.execute("DELETE FROM sensors WHERE sensor_id = %s", (QUIET,))
main._sensors_changed()
pane.rungs, agent_loop.node_session, agent_loop.pane = kept

# a node that cannot read its own sensors yet says so, and shows nothing
main._HOUSE.update(at=0.0, map=[], own={})
broken, main.db = main.db, lambda: (_ for _ in ()).throw(RuntimeError("no database"))
r = stranger.get("/sensors")
main.db = broken
check("private: no answer before the own sensors are known", r.status_code == 503, f"{r.status_code} {r.text[:90]}")

node("private", "off")
for p in LISTS:
    check(f"private {p} at off", stranger.get(p).status_code == 403)
text = read(stranger, EXPORT)
check("the day asked for holds hours", json.loads(text).get("hourly"), text[:120])
check("private /export at off: no id", not any(s in text.replace(NEAR, "") for s in OWN))

# ---- a community node
node("community")
for p in LISTS + OTHERS:
    text = seen[p] = read(stranger, p)
    check(f"community {p} holds no {ROOM}", ROOM not in text and "kits/990022" not in text and "habitaci" not in text)
    check(f"community {p} holds no {KID}", KID not in text)
for p in LISTS:
    got = {i for i in ids(json.loads(seen[p] or "[]")) if not i.startswith(("home-", "om-"))}
    check(f"community {p}: own ids whole, no stand-in", got and got <= OUT | {NEAR}, sorted(got - OUT - {NEAR}) or "none")
    if p in FULL:
        check(f"community {p}: every outdoor sensor it lists", OUT <= got, sorted(OUT - got))
check("community /alerts: both alerts under their sensors", OUT & ids(json.loads(seen["/alerts"] or "[]")) == {KIT, SELF})
check("community: a home nearby stays one", "home-1/outdoor-1" in seen["/sensors"])
check("community: a sensor named by its id still reads as a numbered one", all(
    str(r.get("name") or "Sensor").startswith("Sensor") for r in json.loads(seen["/sensors"] or "[]") if r["sensor_id"] in OUT))
for path, extra in (("/readings", "&limit=5"), ("/history", "&metric=pm25")):
    check(f"community {path}: the id is answered", len(stranger.get(f"{path}?sensor_id={SELF}{extra}").json()) > 1)
    check(f"community {path}: an indoor id is not", stranger.get(f"{path}?sensor_id={ROOM}{extra}").json() == [])
picked = stranger.get(f"/weekly?metric=pm25&sensors={SELF}")
check("community /weekly: the id is answered", picked.status_code == 200 and SELF in picked.text, picked.text[:80])
node("community", "off")
for p in LISTS:
    check(f"community {p} at off", stranger.get(p).status_code == 403)

# ---- a sensor the node has just met, or renamed, is known before the next answer goes out
@contextmanager
def kept():
    """A connection whose writes stay in this transaction, for the code that stores what comes in."""
    with con.transaction():
        yield con


def row(sid: str, **over) -> dict:
    return {"sensor_id": sid, "source": "zz-src", "name": f"Zz name {sid}", "default_name": None, "lat": LAT, "lon": LON,
            "indoor": False, "local": True, "kind": "sensor", "scale": "community", "cadence": None, "meta": {}, **over}


def polled(sid: str) -> None:
    was, main.sources.enabled = main.sources.enabled, lambda hc: [("zz-src", lambda: ([row(sid)], []))]
    try:
        main.poll_once(None)
    finally:
        main.sources.enabled = was


def from_child(sid: str) -> None:
    os.environ["AGGREGATE_TOKEN"] = settings._cache["rows"]["AGGREGATE_TOKEN"] = "zz-hub"
    was, main._admit = main._admit, lambda *a: (sid.split("/")[0], None)
    try:
        r = stranger.post("/aggregates", json={"rows": [{"sensor_id": sid.split("/")[1], "bucket": NOW.isoformat(),
                                                         "metric": "pm25", "mean": 9, "indoor": False}]},
                          headers={"Authorization": "Bearer zz-hub"})
        check("a child's row is stored", r.status_code == 200, r.text[:90])
    finally:
        main._admit = was


WAYS = (("the poll", "zz-new-1", polled), ("a message", "zz-new-2", lambda sid: main._store([row(sid)], [])),
        ("POST /readings", "zz-new-3", lambda sid: stranger.post(
            "/readings", headers=ADMIN, json={"sensor": {"sensor_id": sid, "name": f"Zz name {sid}", "lat": LAT, "lon": LON}})),
        ("a child node", "zz-hut/zz-new-4", from_child))
for how, sid, write in WAYS:
    node("community" if "/" in sid else "private")
    read(stranger, "/sensors")
    main.db = db.db = kept
    write(sid)
    main.db = db.db = shared
    check(f"{how} stored {sid}", sid in keeper.get("/sensors").text)
    text = "".join(read(stranger, p) for p in ("/sensors", "/stats", "/readings?limit=1000"))
    check(f"{how}: {sid} is known at once", sid not in text and f"Zz name {sid}" not in text)
node("private")
read(stranger, "/sensors")
main._sensors_changed()


@contextmanager
def meanwhile():
    """A second request asks while the first is still reading the sensors: it reads too, it does not take the old list."""
    global asked
    if not asked:
        asked = True
        seconds.append((main._house_labels(), main._indoor_ids(), reads[0]))
    reads[0] += 1
    with shared() as c:
        yield c


asked, seconds, reads = False, [], [0]
main.db = meanwhile
main._house_labels()
main.db = shared
check("a second request reads the sensors for itself", seconds and seconds[0][2] == 2, seconds and seconds[0][2])

node("private")
read(stranger, "/sensors")
main.db = db.db = kept
check("a room is named", stranger.patch(f"/sensors/{ROOM}", json={"room": "Zz estudio"}, headers=ADMIN).status_code == 200)
main.db = db.db = shared
check("a new room name is known at once", "Zz estudio" not in read(stranger, "/sensors"))


def unread():
    raise RuntimeError("no database")


# a sensor is stored and the next read of the list fails: no answer, rather than one made from the list before it
for kind, over in (("private", {}), ("community", {"indoor": True})):
    sid = f"zz-late-{kind}"
    node(kind)
    read(stranger, "/sensors")
    main.db = db.db = kept
    main._store([row(sid, **over)], [])
    main.db, db.db = unread, shared
    r = stranger.get("/sensors")
    check(f"{kind}: no answer from a list older than the last change", r.status_code == 503, f"{r.status_code} {sid in r.text}")
    main.db = shared
    check(f"{kind}: it answers again once the list is read", sid not in read(stranger, "/sensors"))

# no stand-in is made up while the node cannot read its own random value: it would change afterwards
node("private")
secret, settings.own_secret = settings.own_secret, lambda key: unread()
r = stranger.get("/sensors")
settings.own_secret = secret
check("no answer without the value the stand-ins are made from", r.status_code == 503, r.status_code)
check("it answers again once the value is read", SELF not in read(stranger, "/sensors"))


def once(real, nth=1):
    """real, but its nth call fails."""
    calls = []

    def f(*a, **k):
        calls.append(1)
        return unread() if len(calls) == nth else real(*a, **k)
    return f


# a read that fails and one that works in the same answer: the answer does not go out half swapped
for path in ("/sensors", f"/readings?sensor_id={SELF}&limit=5"):
    node("private")
    secret, settings.own_secret = settings.own_secret, once(settings.own_secret)
    r = stranger.get(path)
    settings.own_secret = secret
    check(f"{path.split('?')[0]}: no answer when one of its reads of the sensors failed", r.status_code == 503, r.status_code)
node("private")
secret, settings.own_secret = settings.own_secret, once(settings.own_secret)
said = main._unlabelled("Smoke in Zz estudio")
settings.own_secret = secret
check("no sentence in a file when a read of the sensors failed", said is None, said)
said = main._unlabelled("Smoke in Zz estudio")
check("the sentence is back with the next read", (said or "").startswith("Smoke in Room "), said)
node("community")
main._house_labels()
main.db = once(shared, 2)     # the first is the route's own
r = stranger.get("/issues")
main.db = shared
check("/issues: no answer when its read of the indoor sensors failed", r.status_code == 503, r.status_code)

# a question without a sensor in it does not read the sensors
node("private")
main.db = lambda: seconds.append("read") or shared()
seconds.clear()
check("another question is left as it came", main._own_question(b"layout=mobile&x=%20") == b"layout=mobile&x=%20")
check("another question reads no sensors", not seconds, seconds)
main.db = shared


def said_as(o, key: str) -> set:
    """Every text a body holds under this key."""
    if isinstance(o, list):
        return set().union(*(said_as(x, key) for x in o))
    if not isinstance(o, dict):
        return set()
    return {v for k, v in o.items() if k == key and isinstance(v, str)}.union(*(said_as(v, key) for v in o.values()))


# a sensor whose id is also the name of a metric: its id is swapped where an id stands, the metric keeps its name
cur.execute("INSERT INTO sensors (sensor_id, source, name, lat, lon, kind, indoor, local) "
            "VALUES ('temp','zz-src','Zz thermometer',%s,%s,'sensor',false,true)", (LAT, LON))
for h in range(30):
    cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s,'temp','temp',%s)", (NOW - timedelta(hours=h, minutes=2), 29 + h % 4))
node("private")
alias = main._own_ids()["temp"]
for p in ("/sensors", "/readings?limit=1000", "/sparks?metric=temp", "/trust", "/stats"):
    theirs, ours = json.loads(read(stranger, p) or "[]"), json.loads(read(keeper, p) or "[]")
    check(f"{p}: the household sees the id", "temp" in ids(ours))
    check(f"{p}: a stranger sees its stand-in", alias in ids(theirs) and "temp" not in ids(theirs), sorted(ids(theirs))[:9])
    check(f"{p}: the metrics keep their names", said_as(theirs, "metric") == said_as(ours, "metric"), said_as(theirs, "metric"))
theirs = json.loads(read(stranger, "/issues"))
check("/issues: the metrics keep their names", said_as(theirs, "metric") == said_as(json.loads(read(keeper, "/issues")), "metric"), said_as(theirs, "metric"))
check("/issues: no stand-in where a metric stands", f'"{alias}":' not in json.dumps(theirs))

week = stranger.get(f"/weekly?metric=temp&sensors={alias}")
got = week.json() if week.status_code == 200 else {}
rows = [r for p in got.get("parts", {}).values() if isinstance(p, dict) for r in p.get("rows") or []]
check("/weekly: a stranger sees its stand-in", alias in said_as(got, "id") and "temp" not in said_as(got, "id") and got.get("picked") == [alias],
      week.text[:80])
check("/weekly: and in the rows of its parts", bool(rows) and not any("temp" in r for r in rows if isinstance(r, list)), len(rows))
check("/weekly: the metric keeps its name", got.get("metric") == "temp", got.get("metric"))
said = main._unlabelled("temp is silent since noon")
check("a sentence in a file has the stand-in of a sensor called like a metric", said == f"{alias} is silent since noon", said)
main._HOUSE["own"]["zz_level"] = ("Sensor 9", False)     # called like a metric only a pack knows
got = json.loads(main._unhoused(b'{"metric": "zz_level", "metrics": ["zz_level"], "sensor_id": "zz_level", "zz_level": 1}', "/readings"))
check("a metric's name stays under metric", (got["metric"], got["metrics"]) == ("zz_level", ["zz_level"]), got)
check("the sensor called like it is swapped", got["sensor_id"] == "Sensor 9", got)

# ---- the node's own random value: made once, kept in the database, the same for every process that asks
con.rollback()
was, settings._cache["rows"], settings._cache["at"] = settings._cache["rows"], {}, time.time()
try:
    one = settings.own_secret("ZZ_TEST_SALT")
    two = settings.own_secret("ZZ_TEST_SALT")
    settings._cache.update(at=time.time(), rows={})      # another process, which has not read the table yet
    three = settings.own_secret("ZZ_TEST_SALT")
    check("own_secret is long and random", len(one) == 64 and one != settings.own_secret("ZZ_TEST_SALT_2"), one)
    check("own_secret is made once", one == two == three, (one, two, three))
finally:
    settings._cache["rows"] = was
    with psycopg.connect(url, autocommit=True) as c:
        c.execute("DELETE FROM settings WHERE key LIKE 'ZZ_TEST_SALT%%'")

con.rollback()
if FAILS:
    print(f"{len(FAILS)} failed\n  " + "\n  ".join(FAILS))
    sys.exit(1)
print("own ids on Postgres: ok")
