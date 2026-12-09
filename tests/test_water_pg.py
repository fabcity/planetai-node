"""Rain days and what neighbours answer (app/water.py), on a real database.

Inside one transaction that is rolled back: sensors and readings for a day, subscribers, then the module's own calls.
Needs a Postgres with init.sql applied, at RHO_PG_URL (CI's lint job starts one); without it the suite skips.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_water_pg.py
"""
import json
import os
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - rain days and answers on a real database skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

sys.path.insert(0, "app")
out = tempfile.mkdtemp()
os.environ.update({"NODE_TZ": "Asia/Makassar", "NODE_LAT": "-8.8", "NODE_LON": "115.1", "NODE_NAME": "wtest",
                   "PACK_OUT": out, "DATABASE_URL": url})
Path(out, "terrain", "wtest").mkdir(parents=True)
TERRAIN = Path(out, "terrain", "wtest", "terrain.json")


def terrain(points, **over):
    """A terrain.json as the pack's fetch writes it, for this node's point."""
    TERRAIN.write_text(json.dumps({"lat": -8.8, "lon": 115.1, "radius_m": 5000, "dem": {"kind": "copernicus"},
                                   "low_points": points} | over))


terrain([{"id": "lp1", "lat": -8.8100, "lon": 115.0900}, {"id": "lp2", "lat": -8.7900, "lon": 115.1200}])
import settings  # noqa: E402
KEEPER = "9000001"
settings._cache = {"at": time.time() + 1e9, "rows": {"WATER_SALT": "test-salt", "TELEGRAM_CHAT_IDS": KEEPER, "WATER_ASK": "1"}}
import water  # noqa: E402

con = psycopg.connect(url, row_factory=dict_row)          # one transaction, rolled back: nothing stays
cur = con.cursor()
DAY = date(2026, 12, 3)
TZ = timezone(timedelta(hours=8))
at = lambda h, d=DAY: datetime(d.year, d.month, d.day, h, 0, tzinfo=TZ)  # noqa: E731


def sensor(sid, local, kind="sensor", indoor=False, lat=-8.8, lon=115.1):
    cur.execute("INSERT INTO sensors (sensor_id, source, name, lat, lon, indoor, local, kind) VALUES "
                "(%s, 'w-test', %s, %s, %s, %s, %s, %s)", (sid, sid, lat, lon, indoor, local, kind))


def reading(sid, metric, ts, v):
    cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, %s, %s, %s)", (ts, sid, metric, v))


def clean():
    for t in ("readings", "water_answers", "rain_days", "subscribers"):
        cur.execute(f"DELETE FROM {t}" + (" WHERE sensor_id LIKE 'w-%%'" if t == "readings" else ""))
    cur.execute("DELETE FROM sensors WHERE sensor_id LIKE 'w-%'")


def sub(chat):
    cur.execute("INSERT INTO subscribers (chat_id) VALUES (%s)", (chat,))


def asked():
    cur.execute("INSERT INTO rain_days (day, mm, source, asked_at) VALUES (%s, 30, 'w-gauge', %s) "
                "ON CONFLICT (day) DO UPDATE SET asked_at = EXCLUDED.asked_at", (DAY, at(23)))


def rows():
    cur.execute("SELECT * FROM water_answers ORDER BY who")
    return cur.fetchall()


NOW = at(20, DAY + timedelta(days=1))                    # the next evening: open


def test_gauge_beats_station():
    clean()
    sensor("w-gauge", True)
    sensor("w-station", False, lat=-8.9)
    for h in (1, 2):
        reading("w-gauge", "rain", at(h), 3.0)
        reading("w-gauge", "rain", at(h) + timedelta(minutes=30), 5.0)       # hour mean 4 each: 8 mm
    reading("w-station", "rainfall_day", at(23), 50.0)
    assert water.measured(cur, DAY) == (8.0, "w-gauge"), water.measured(cur, DAY)


def test_station_when_no_gauge():
    clean()
    sensor("w-near", False, lat=-8.85)
    sensor("w-far", False, lat=-9.4)
    reading("w-near", "rainfall_day", at(23), 12.5)
    reading("w-far", "rainfall_day", at(23), 40.0)
    assert water.measured(cur, DAY) == (12.5, "w-near")
    clean()
    sensor("w-st", False)
    reading("w-st", "rainfall_24h", at(6), 9.0)
    reading("w-st", "rainfall_24h", at(18), 21.0)
    reading("w-st", "rainfall_24h", at(23) + timedelta(hours=2), 70.0)       # next local day: not this one
    assert water.measured(cur, DAY) == (21.0, "w-st")
    assert water.measured(cur, DAY + timedelta(days=5)) is None


def test_model_rain_is_not_measured():
    clean()
    sensor("w-om", True, kind="model")
    reading("w-om", "precipitation", at(5), 15.0)
    sensor("forecast-w", False, kind="model")
    reading("forecast-w", "fc_rain", at(7), 15.0)
    assert water.measured(cur, DAY) is None
    assert water.note_day(cur, DAY) is None


def test_note_day_keeps_the_ask():
    clean()
    sensor("w-gauge", True)
    reading("w-gauge", "rain", at(3), 22.0)
    got = water.note_day(cur, DAY)
    assert got["mm"] == 22.0 and got["source"] == "w-gauge" and got["fc_mm"] is None, got
    asked()
    reading("w-gauge", "rain", at(4), 2.0)
    water.note_day(cur, DAY)
    cur.execute("SELECT mm, asked_at FROM rain_days WHERE day = %s", (DAY,))
    r = cur.fetchone()
    assert r["mm"] == 24.0 and r["asked_at"] is not None, r


def test_fc_mm_is_one_source():
    clean()
    sensor("w-gauge", True)
    reading("w-gauge", "rain", at(3), 22.0)
    cur.execute("INSERT INTO sensors (sensor_id, source, name, kind) VALUES ('forecast-bmkg', 'w-test', 'b', 'model') "
                "ON CONFLICT DO NOTHING")
    cur.execute("INSERT INTO sensors (sensor_id, source, name, kind) VALUES ('forecast-om', 'w-test', 'o', 'model') "
                "ON CONFLICT DO NOTHING")
    reading("forecast-bmkg", "fc_rain", at(3), 4.0)
    reading("forecast-bmkg", "fc_rain", at(6), 6.0)
    reading("forecast-om", "fc_rain", at(3), 100.0)
    assert water.note_day(cur, DAY)["fc_mm"] == 10.0
    cur.execute("DELETE FROM readings WHERE sensor_id IN ('forecast-bmkg', 'forecast-om')")
    cur.execute("DELETE FROM sensors WHERE sensor_id IN ('forecast-bmkg', 'forecast-om') AND source = 'w-test'")


def test_answer_once_a_person():
    clean()
    asked()
    sub("5001")
    assert water.answer(cur, "5001", DAY, True, "lp1", NOW) == "stored"
    assert water.answer(cur, "5001", DAY, False, "lp1", NOW) == "stored"
    r = rows()
    assert len(r) == 1 and r[0]["answer"] is False, r


def test_stranger_is_unknown():
    clean()
    asked()
    assert water.answer(cur, "5002", DAY, True, "lp1", NOW) == "unknown"
    assert rows() == []


def test_closed_after_48_hours():
    clean()
    asked()
    sub("5001")
    late = at(0, DAY + timedelta(days=1)) + timedelta(hours=49)              # end of DAY is 00:00 of the next day
    assert water.answer(cur, "5001", DAY, True, "lp1", late) == "closed"
    just = at(0, DAY + timedelta(days=1)) + timedelta(hours=47)
    assert water.answer(cur, "5001", DAY, True, "lp1", just) == "stored"
    cur.execute("DELETE FROM rain_days")                                     # never asked: closed
    assert water.answer(cur, "5001", DAY, True, "lp1", NOW) == "closed"


def test_bad_low_point_is_unknown():
    clean()
    asked()
    sub("5001")
    assert water.answer(cur, "5001", DAY, True, "lp9", NOW) == "unknown"
    assert rows() == []
    assert water.answer(cur, "5001", DAY, True, None, NOW) == "stored"       # somewhere else


def test_yes_day_needs_two_or_the_keeper():
    clean()
    asked()
    sub("5001")
    sub("5002")
    water.answer(cur, "5001", DAY, True, "lp1", NOW)
    assert water.yes_days(cur) == {} and water.confirmed(cur) == {}
    water.answer(cur, "5002", DAY, True, "lp1", NOW)
    assert water.yes_days(cur) == {"lp1": [DAY]} and water.confirmed(cur) == {"lp1": 1}
    water.answer(cur, "5002", DAY, False, "lp1", NOW)                        # one changed their mind
    assert water.confirmed(cur) == {}
    water.answer(cur, KEEPER, DAY, True, "lp2", NOW)                         # the keeper needs no subscribers row
    assert water.yes_days(cur) == {"lp2": [DAY]} and water.confirmed(cur) == {"lp2": 1}
    water.answer(cur, KEEPER, DAY, True, None, NOW)
    assert water.yes_days(cur) == {None: [DAY]} and water.confirmed(cur) == {}


def test_forget_keeps_the_answer_and_drops_the_link():
    clean()
    asked()
    sub("5001")
    water.answer(cur, "5001", DAY, True, "lp1", NOW)
    before = water.who("5001")
    water.forget(cur, "5001")
    r = rows()
    assert len(r) == 1 and r[0]["who"] != before and r[0]["who"].startswith("gone-"), r
    assert all(x["who"] != water.who("5001") for x in r)
    # the same chat, subscribed again, is a new person
    assert water.answer(cur, "5001", DAY, False, "lp1", NOW) == "stored" and len(rows()) == 2
    water.forget(cur, KEEPER)                                                # the keeper's row stays the keeper's
    assert water.who(KEEPER) == "keeper"


def test_stop_forgets():
    import feeds
    clean()
    asked()
    sub("5001")
    water.answer(cur, "5001", DAY, True, "lp1", NOW)
    before = water.who("5001")
    assert feeds.stop(cur, "5001") is True
    r = rows()
    assert len(r) == 1 and r[0]["who"] != before and r[0]["who"].startswith("gone-"), r


def test_hash_is_not_the_chat():
    clean()
    asked()
    sub("5001")
    water.answer(cur, "5001", DAY, True, None, NOW)
    water.answer(cur, KEEPER, DAY, True, None, NOW)
    for r in rows():
        assert "5001" not in r["who"] and KEEPER not in r["who"], r
    assert water.who(KEEPER) == "keeper" and len(water.who("5001")) == 64


def queue():
    cur.execute("SELECT * FROM feed_queue WHERE rule_id = 'water/ask' ORDER BY id")
    return cur.fetchall()


def gauge_day(mm):
    sensor("w-gauge", True)
    reading("w-gauge", "rain", at(3), mm)


def test_gate_off_by_default_asks_nothing():
    clean(); cur.execute("DELETE FROM feed_queue"); os.environ["NODE_KIND"] = "community"
    gauge_day(40.0)
    nxt = DAY + timedelta(days=1)
    for v in (None, "0", ""):
        settings._cache["rows"].pop("WATER_ASK", None)
        if v is not None:
            settings._cache["rows"]["WATER_ASK"] = v
        assert water.ask_pass(cur, at(9, nxt)) is False and queue() == []
    cur.execute("SELECT asked_at FROM rain_days WHERE day = %s", (DAY,))
    r = cur.fetchone()
    assert r is None or r["asked_at"] is None, r
    settings._cache["rows"]["WATER_ASK"] = "1"


def test_gate_off_still_records_the_day_once_and_never_asks():
    clean(); cur.execute("DELETE FROM feed_queue"); os.environ["NODE_KIND"] = "community"
    gauge_day(40.0)
    nxt = DAY + timedelta(days=1)
    settings._cache["rows"]["WATER_ASK"] = "0"
    calls = []
    real = water.measured
    water.measured = lambda c, d: (calls.append(d), real(c, d))[1]
    try:
        for h in (7, 8, 9, 12):
            assert water.ask_pass(cur, at(h, nxt)) is False
        assert calls == [DAY], calls                                          # measured once, not on every pass
        cur.execute("SELECT mm, asked_at, noted_at FROM rain_days WHERE day = %s", (DAY,))
        r = cur.fetchone()
        assert r["mm"] == 40.0 and r["asked_at"] is None and r["noted_at"] is not None and queue() == [], r
        assert water.ask_pass(cur, at(8, nxt + timedelta(days=1))) is False   # a later day tries that day, not this one
        assert calls == [DAY, nxt], calls
        water.ask_pass(cur, at(9, nxt + timedelta(days=1)))
        assert calls == [DAY, nxt], "a day nothing measured is tried once a local day"
    finally:
        water.measured = real
        settings._cache["rows"]["WATER_ASK"] = "1"


def test_repeated_passes_do_not_re_measure_when_on():
    clean(); cur.execute("DELETE FROM feed_queue"); os.environ["NODE_KIND"] = "community"
    gauge_day(25.0)
    nxt = DAY + timedelta(days=1)
    calls = []
    real = water.measured
    water.measured = lambda c, d: (calls.append(d), real(c, d))[1]
    try:
        assert water.ask_pass(cur, at(7, nxt)) is True
        for h in (8, 9, 10):
            assert water.ask_pass(cur, at(h, nxt)) is False
        assert calls == [DAY] and len(queue()) == 1, calls
    finally:
        water.measured = real


def test_asks_once_after_seven():
    clean(); cur.execute("DELETE FROM feed_queue"); os.environ["NODE_KIND"] = "community"
    gauge_day(25.0)
    nxt = DAY + timedelta(days=1)
    assert water.ask_pass(cur, at(6, nxt) + timedelta(minutes=59)) is False and queue() == []
    assert water.ask_pass(cur, at(7, nxt)) is True
    q = queue()
    assert len(q) == 1 and q[0]["feed"] == "rain" and q[0]["urgent"] is False, q
    assert q[0]["texts"]["en"] == "It rained 25 mm yesterday. Did water stand or run near you?", q[0]["texts"]
    assert q[0]["texts"]["id"].startswith("Kemarin hujan 25 mm")
    assert q[0]["keyboard"]["en"][0][0]["callback_data"] == "wa:20261203:y" and q[0]["keyboard"]["id"][0][1]["text"] == "Tidak"
    assert water.ask_pass(cur, at(8, nxt)) is False and len(queue()) == 1
    cur.execute("SELECT asked_at FROM rain_days WHERE day = %s", (DAY,))
    assert cur.fetchone()["asked_at"] is not None


def test_no_question_under_twenty_mm():
    clean(); cur.execute("DELETE FROM feed_queue"); os.environ["NODE_KIND"] = "community"
    gauge_day(19.0)
    assert water.ask_pass(cur, at(9, DAY + timedelta(days=1))) is False and queue() == []


def test_house_node_never_asks():
    clean(); cur.execute("DELETE FROM feed_queue")
    gauge_day(40.0)
    for kind in ("home", ""):
        os.environ["NODE_KIND"] = kind
        assert water.ask_pass(cur, at(9, DAY + timedelta(days=1))) is False and queue() == []
    os.environ["NODE_KIND"] = "community"


def test_where_step_only_with_low_points():
    clean(); asked(); sub("5001")
    got = water.tap(cur, "5001", "wa:20261203:y", "en", NOW)
    assert got["text"].startswith("Where?"), got
    kb = got["keyboard"]
    assert [b[0]["callback_data"] for b in kb] == ["wp:20261203:lp1", "wp:20261203:lp2", "wp:20261203:x"], kb
    assert kb[-1][0]["text"] == "Somewhere else"
    assert all("115" not in b[0]["text"] and "-8.8" not in b[0]["text"] for b in kb)
    old = TERRAIN.read_text()
    try:
        txt = water.card(cur, "5001", DAY, "where", "en")["keyboard"][0][0]["text"]
        sector, dist = txt.split(", ")
        assert sector in water.WORDS["en"]["sectors"] and dist.endswith(" m") and int(dist[:-2]) % 100 == 0 and int(dist[:-2]) >= 100, txt
        terrain([])
        got = water.tap(cur, "5001", "wa:20261203:y", "en", NOW)
        assert got["text"].startswith("Thank you") and got["keyboard"] is None, got
        assert rows()[0]["answer"] is True and rows()[0]["low_point"] is None
    finally:
        TERRAIN.write_text(old)
    got = water.tap(cur, "5001", "wp:20261203:lp2", "en", NOW)
    assert got["text"].startswith("Thank you") and rows()[0]["low_point"] == "lp2", rows()
    assert water.tap(cur, "5001", "wp:20261203:lp9", "en", NOW) is None
    assert water.tap(cur, "5001", "wa:20261203:maybe", "en", NOW) is None
    assert water.tap(cur, "5002", "wa:20261203:y", "en", NOW) is None and len(rows()) == 1       # not a subscriber
    assert water.tap(cur, "5001", "wa:20261201:y", "en", NOW)["text"] == "This question has closed."


def test_no_points_when_the_terrain_route_would_not_show_them():
    old = TERRAIN.read_text()
    pts = [{"id": "lp1", "lat": -8.81, "lon": 115.09}]
    try:
        terrain(pts)
        assert [p["id"] for p in water._low_points()] == ["lp1"]
        terrain(pts, dem={"kind": "file", "path": "/dem.tif"})                  # an own DEM: no path set, so stale for this node
        assert water._low_points() == []
        os.environ["TERRAIN_DEM_PATH"] = "/dem.tif"
        try:
            assert water._low_points() == []                                    # an own DEM with no licence is not shown
            os.environ["TERRAIN_DEM_LICENCE"] = "survey, open"
            assert [p["id"] for p in water._low_points()] == ["lp1"]
        finally:
            os.environ.pop("TERRAIN_DEM_PATH"); os.environ.pop("TERRAIN_DEM_LICENCE", None)
        terrain(pts, lat=-8.5)                                                  # computed around another point
        assert water._low_points() == []
        terrain(pts, radius_m=2000)                                             # or another square
        assert water._low_points() == []
        TERRAIN.unlink()
        assert water._low_points() == []
    finally:
        TERRAIN.write_text(old)
    assert len(water._low_points()) == 2
    clean(); asked(); sub("5001")
    TERRAIN.write_text(json.dumps({"low_points": [{"id": "lp1"}]}))              # not a result for this place
    try:
        assert water.tap(cur, "5001", "wa:20261203:y", "en", NOW)["text"].startswith("Thank you")
    finally:
        TERRAIN.write_text(old)


def test_thanks_hides_small_counts():
    clean(); asked()
    for c in ("5001", "5002", "5003"):
        sub(c)
    water.answer(cur, "5001", DAY, False, None, NOW)
    water.answer(cur, "5002", DAY, True, None, NOW)
    assert water.card(cur, "5001", DAY, "thanks", "en") == {"text": "Thank you.", "keyboard": None}
    water.answer(cur, "5003", DAY, False, None, NOW)
    got = water.card(cur, "5001", DAY, "thanks", "en")
    assert got["text"] == "Thank you. 3 neighbours have answered for 3 December." and got["keyboard"] is None, got
    assert water.card(cur, "5001", DAY, "thanks", "id")["text"].startswith("Terima kasih. 3 tetangga")


def test_card_never_holds_the_chat():
    clean(); asked(); sub("5001")
    for step in ("ask", "where", "thanks"):
        assert "5001" not in json.dumps(water.card(cur, "5001", DAY, step, "en"))
    assert "5001" not in json.dumps(water.tap(cur, "5001", "wa:20261203:y", "en", NOW))


def test_real_route_body_holds_neither_chat_nor_hash():
    import subscribers
    from fastapi.testclient import TestClient
    import main
    clean(); sub("5001")
    yday = datetime.now(water._tz()).date() - timedelta(days=1)      # the route reads the real clock: an open day
    cur.execute("INSERT INTO rain_days (day, mm, source, asked_at) VALUES (%s, 30, 'w-gauge', now())", (yday,))
    ymd = yday.strftime("%Y%m%d")
    class _Con:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def cursor(self): return cur_ctx
    class _Cur:
        def __enter__(self): return cur
        def __exit__(self, *a): return False
    cur_ctx = _Cur()
    subscribers._db = lambda: _Con()
    os.environ["ADMIN_TOKEN"] = "admin-tok"
    h = water.who("5001")
    c = TestClient(main.app)
    for data in (f"wa:{ymd}:y", f"wp:{ymd}:lp1", f"wa:{ymd}:n"):
        r = c.post("/subscribers/answer", json={"chat": "5001", "data": data}, headers={"Authorization": "Bearer admin-tok"})
        assert r.status_code == 200 and "5001" not in r.text and h not in r.text, (r.status_code, r.text)
    assert len(rows()) == 1 and rows()[0]["who"] == h and rows()[0]["answer"] is False, rows()


def test_the_terrain_route_reads_the_counts_from_a_real_connection():
    """The route opens its own connection, so this test commits one row of its own and removes it again."""
    import importlib.util  # noqa: PLC0415
    spec = importlib.util.spec_from_file_location("wg_routes", "packs/terrain/routes.py")
    routes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(routes)
    day = date(2001, 1, 1)
    with psycopg.connect(url, autocommit=True) as other:
        try:
            other.execute("INSERT INTO rain_days (day, mm, source) VALUES (%s, 30, 'w-gauge')", (day,))
            other.execute("INSERT INTO water_answers (day, who, answer, low_point, at) VALUES (%s, 'keeper', true, 'lp1', now())", (day,))
            got = routes._lines()
            assert got["lp1"]["yes_days"] == 1 and got["lp1"]["needed"] == 3 and got["lp1"]["line_mm"] is None, got
        finally:
            other.execute("DELETE FROM water_answers WHERE day = %s", (day,))
            other.execute("DELETE FROM rain_days WHERE day = %s", (day,))
    assert all(v["yes_days"] == 0 for v in routes._lines().values())


def day_n(n):
    return DAY + timedelta(days=n)


def rain_day(day, mm, asked_at=True):
    cur.execute("INSERT INTO rain_days (day, mm, source, asked_at) VALUES (%s, %s, 'w-gauge', %s) "
                "ON CONFLICT (day) DO UPDATE SET mm = EXCLUDED.mm, asked_at = EXCLUDED.asked_at",
                (day, mm, at(23, day) if asked_at else None))


def say(day, chat, yes, low=None):
    cur.execute("INSERT INTO water_answers (day, who, answer, low_point) VALUES (%s, %s, %s, %s)",
                (day, water.who(chat), yes, low))


def three_yes_days():
    for i, mm in enumerate((62, 40, 55)):
        rain_day(day_n(i), mm)
        say(day_n(i), KEEPER, True, "lp1")


def test_line_after_three_yes_days():
    clean(); three_yes_days()
    got = water.lines(cur)
    assert got["lp1"] == {"yes_days": 3, "needed": 3, "line_mm": 40.0, "no_above": 0}, got
    assert got["lp2"] == {"yes_days": 0, "needed": 3, "line_mm": None, "no_above": 0}, got


def test_the_line_is_kept_to_a_tenth_of_a_millimetre():
    clean()
    for i, mm in enumerate((37.833333333333336, 50, 61)):
        rain_day(day_n(i), mm)
        say(day_n(i), KEEPER, True, "lp1")
    assert water.lines(cur)["lp1"]["line_mm"] == 37.8, water.lines(cur)["lp1"]


def test_two_no_days_above_hold_the_line():
    clean(); three_yes_days()
    for i, mm in ((3, 45), (4, 70)):
        rain_day(day_n(i), mm)
        say(day_n(i), KEEPER, False)
    got = water.lines(cur)["lp1"]
    assert got["line_mm"] is None and got["no_above"] == 2 and got["yes_days"] == 3, got


def test_a_no_day_is_not_one_for_a_point_confirmed_that_day():
    clean(); three_yes_days()
    sub("5001"); sub("5002")
    rain_day(day_n(3), 70)
    say(day_n(3), "5001", False); say(day_n(3), "5002", False); say(day_n(3), KEEPER, True, "lp1")
    assert water.no_days(cur) == {day_n(3): {"lp1"}}, water.no_days(cur)
    got = water.lines(cur)
    assert got["lp1"]["no_above"] == 0 and got["lp1"]["line_mm"] == 40.0, got
    assert got["lp2"]["no_above"] == 0, got       # lp2 has no Yes day, so no line to be above
    for i, mm in ((4, 50), (5, 60)):
        rain_day(day_n(i), mm); say(day_n(i), KEEPER, False)
    assert water.lines(cur)["lp1"]["no_above"] == 2


def test_one_no_is_not_a_no_day():
    clean(); three_yes_days(); sub("5001")
    rain_day(day_n(3), 90); say(day_n(3), "5001", False)
    assert water.no_days(cur) == {}
    assert water.lines(cur)["lp1"]["no_above"] == 0 and water.lines(cur)["lp1"]["line_mm"] == 40.0


def test_a_day_nobody_was_asked_is_not_a_no_day():
    clean(); three_yes_days()
    rain_day(day_n(3), 90, asked_at=False); say(day_n(3), KEEPER, False)
    assert water.no_days(cur) == {}


def test_yes_day_without_mm_is_left_out():
    clean(); three_yes_days()
    assert water.lines(cur)["lp1"]["line_mm"] == 40.0
    cur.execute("DELETE FROM rain_days WHERE day = %s", (day_n(1),))     # mm is NOT NULL: the row goes
    got = water.lines(cur)["lp1"]
    assert got["yes_days"] == 2 and got["line_mm"] is None, got


def test_point_gone_from_terrain_has_no_line():
    clean(); three_yes_days()
    for i in range(10, 13):
        rain_day(day_n(i), 50); say(day_n(i), KEEPER, True, "lp9")
    assert "lp9" not in water.lines(cur) and set(water.lines(cur)) == {"lp1", "lp2"}, water.lines(cur)


ok = 0
for name, fn in list(globals().items()):
    if name.startswith("test_"):
        fn()
        ok += 1
con.rollback()
print(f"  ok - {ok} rain day checks on a real database")
