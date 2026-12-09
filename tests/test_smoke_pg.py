"""The smoke-day record on a real database: the smoke_days table, wind_rows' SQL, write() over many windows, rows().

Makes its own rows (sensor ids start `smoke-test-`, days in 2020 and 2026-10) and removes them at the end; the days it
writes are removed by date. Meant for a throwaway Postgres with init.sql applied (as CI's lint job starts): write()
walks from the oldest reading, so other readings in the database would be walked too.
Needs a Postgres at RHO_PG_URL; without it the suite skips.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_smoke_pg.py
"""
import os
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - smoke days on a real database skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("PACKS_DIR", "packs")
sys.path.insert(0, os.path.join(ROOT, "app"))
sys.path.insert(0, os.path.join(ROOT, "packs/fire"))
import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402
import issues  # noqa: E402
import smoke  # noqa: E402
import smoke_core  # noqa: E402

BALI = ZoneInfo("Asia/Makassar")
MADRID = ZoneInfo("Europe/Madrid")
DECL = issues.load()
con = psycopg.connect(url, autocommit=True, row_factory=dict_row, options="-c timezone=Asia/Makassar")
cur = con.cursor()
PRE = "smoke-test-"


def clean():
    cur.execute("DELETE FROM smoke_days WHERE day < '2021-01-01' OR day >= '2026-10-01'")
    cur.execute("DELETE FROM readings_1h_done WHERE sensor_id LIKE 'smoke-test-%'")
    cur.execute("DELETE FROM readings WHERE sensor_id LIKE 'smoke-test-%'")
    cur.execute("DELETE FROM sensors WHERE sensor_id LIKE 'smoke-test-%'")


def sensor(sid, source="smoke-test-src", kind="sensor", local=False, indoor=False):
    cur.execute("INSERT INTO sensors (sensor_id, source, name, lat, lon, indoor, local, kind) "
                "VALUES (%s, %s, %s, -8.8, 115.1, %s, %s, %s) ON CONFLICT DO NOTHING",
                (PRE + sid, source, sid, indoor, local, kind))
    return PRE + sid


def local_midnight(d, tz=BALI):
    return datetime(d.year, d.month, d.day, tzinfo=tz).astimezone(timezone.utc)


def seed_air(first, days, smoke=()):
    """Four ring stations, 10 µg/m³ every hour for `days` Bali days from `first`; `smoke` is [(day_index, hour)] at 60."""
    ids = [sensor(f"ring{i}") for i in range(4)]
    t0 = local_midnight(first)
    rows = []
    for h in range(days * 24):
        b = t0 + timedelta(hours=h)
        lb = b.astimezone(BALI)
        v = 60.0 if ((lb.date() - first).days, lb.hour) in smoke else 10.0
        rows += [(b, sid, "pm25", v, v, v) for sid in ids]
    wind(ids[0], t0, "pm25", 10.0)                                   # the oldest raw reading, where write() starts
    cur.executemany("INSERT INTO readings_1h_done (bucket, sensor_id, metric, mean, min, max, n) "
                    "VALUES (%s, %s, %s, %s, %s, %s, 12)", rows)


def wind(sid, ts, metric, value):
    """One raw reading."""
    cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (ts, sid, metric, value))


FIRST = date(2020, 3, 1)
NOW = datetime(2020, 3, 21, 12, tzinfo=BALI)          # yesterday is the 20th, the last of 20 seeded days


def test_write_then_rows():
    seed_air(FIRST, 20, smoke=[(17, 8), (17, 9), (17, 10)])         # 18 March, three hours
    own = sensor("anemometer", local=True)
    for h in (8, 9, 10):
        t = local_midnight(date(2020, 3, 18)) + timedelta(hours=h)
        wind(own, t, "wind_direction", 315.0)
        wind(own, t, "wind_speed", 10.8)          # km/h, 3 m/s
    n = smoke.write(cur, DECL, now=NOW)
    got = {r["day"]: r for r in smoke.rows(cur)}
    assert n == 6 and sorted(got) == [f"2020-03-{d:02d}" for d in range(15, 21)], sorted(got)   # 14 days after the first reading
    r = got["2020-03-18"]
    assert (r["smoke_hours"], r["sector"], r["wind"], r["distance"], r["first_hour"]) == (3, "NW", "measured", "ring", 8), r
    assert r["hour_mask"] == (1 << 8 | 1 << 9 | 1 << 10) and r["peak"] == 60.0 and r["stations"] == 4 and r["judged_hours"] == 24
    assert r["rule"] == smoke_core.rule_id()
    assert sum(x["smoke_hours"] for x in got.values()) == 3 and got["2020-03-17"]["wind"] == "none" and got["2020-03-17"]["sector"] is None
    assert not [k for k in r if k in ("lat", "lon", "bearing", "deg", "point", "street", "station")]


def test_silent_day_inside_the_record_has_a_row():
    cur.execute("DELETE FROM readings_1h_done WHERE bucket >= %s AND bucket < %s AND sensor_id LIKE 'smoke-test-ring%%'",
                (local_midnight(date(2020, 3, 17)), local_midnight(date(2020, 3, 18))))
    cur.execute("DELETE FROM smoke_days WHERE day < '2021-01-01'")
    smoke.write(cur, DECL, since=date(2020, 3, 1), now=NOW)          # asked from before the record starts
    got = {x["day"]: x for x in smoke.rows(cur)}
    r = got["2020-03-17"]
    assert r["judged_hours"] == 0 and r["smoke_hours"] == 0 and r["sector"] is None, r
    assert min(got) == "2020-03-15", f"no row before the record starts: {min(got)}"


def test_write_twice_is_one_row():
    again = smoke.write(cur, DECL, now=NOW)
    cur.execute("SELECT count(*) AS n FROM smoke_days WHERE day < '2021-01-01'")
    assert again == smoke.REREAD_DAYS and cur.fetchone()["n"] == 6, again      # the newest three days are read again, as the same rows
    # an explicit since re-reads the days and upserts them: still one row each
    assert smoke.write(cur, DECL, since=date(2020, 3, 18), now=NOW) == 3
    cur.execute("SELECT count(*) AS n FROM smoke_days WHERE day < '2021-01-01'")
    assert cur.fetchone()["n"] == 6


def test_trailing_silent_day_is_read_again():
    clean()
    seed_air(FIRST, 20)
    day = date(2020, 3, 20)
    gone = (local_midnight(day), local_midnight(day + timedelta(days=1)))
    cur.execute("SELECT * FROM readings_1h_done WHERE bucket >= %s AND bucket < %s AND sensor_id LIKE 'smoke-test-ring%%'", gone)
    held = cur.fetchall()
    cur.execute("DELETE FROM readings_1h_done WHERE bucket >= %s AND bucket < %s AND sensor_id LIKE 'smoke-test-ring%%'", gone)
    assert smoke.write(cur, DECL, now=NOW) == 6
    last = smoke.rows(cur)[-1]
    assert last["day"] == "2020-03-20" and last["judged_hours"] == 0, last
    assert smoke.write(cur, DECL, now=NOW) == 3, "nothing new: the newest three days are read again, the silent one still silent"
    assert smoke.rows(cur)[-1]["judged_hours"] == 0
    cur.executemany("INSERT INTO readings_1h_done (bucket, sensor_id, metric, mean, min, max, n) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    [(h["bucket"], h["sensor_id"], h["metric"], h["mean"], h["min"], h["max"], h["n"]) for h in held])
    assert smoke.write(cur, DECL, now=NOW) == 3
    got = smoke.rows(cur)
    assert len(got) == 6 and got[-1]["judged_hours"] == 24, got[-1]
    assert smoke.write(cur, DECL, now=NOW) == 3 and len(smoke.rows(cur)) == 6


def test_old_non_air_reading_does_not_move_the_start():
    clean()
    seed_air(FIRST, 20)
    old = sensor("yearly", source="smoke-test-place", kind="model")
    wind(old, datetime(2016, 6, 1, tzinfo=timezone.utc), "place_count", 3.0)           # a yearly count dated 2016
    assert smoke.start(cur, DECL, now=NOW) == date(2020, 3, 15)
    assert smoke.write(cur, DECL, now=NOW) == 6
    assert smoke.rows(cur)[0]["day"] == "2020-03-15"
    clean()
    assert smoke.start(cur, DECL, now=NOW) is None


def test_rule_change_rewrites():
    cur.execute("UPDATE smoke_days SET rule = 'x', smoke_hours = 99 WHERE day < '2021-01-01'")
    n = smoke.write(cur, DECL, now=NOW)
    cur.execute("SELECT rule, smoke_hours FROM smoke_days WHERE day = '2020-03-18'")
    r = cur.fetchone()
    assert n == 6 and r["rule"] == smoke_core.rule_id() and r["smoke_hours"] == 3, (n, r)


def test_wind_prefers_measured():
    d = date(2020, 3, 18)
    h = local_midnight(d) + timedelta(hours=20)                      # 20:00 Bali, no row of ours yet
    fc = sensor("fc", source="forecast-bmkg", kind="model")
    own = sensor("anemometer", local=True)
    for hh in (20, 21):
        wind(fc, h + timedelta(hours=hh - 20), "fc_wind_direction", 90.0)
        wind(fc, h + timedelta(hours=hh - 20), "fc_wind_speed", 36.0)           # km/h
    wind(own, h, "wind_direction", 350.0)
    wind(sensor("anemometer2", local=True), h, "wind_direction", 10.0)         # the mean of 350 and 10 is north, not 180
    wind(own, h, "wind_speed", 7.2)               # km/h, 2 m/s
    w = smoke.wind_rows(cur, h - timedelta(hours=1), h + timedelta(hours=3))
    deg, spd, how = w[h.astimezone(BALI)]
    assert how == "measured" and (deg < 1 or deg > 359) and abs(spd - 2.0) < 1e-9, (deg, spd, how)
    deg, spd, how = w[(h + timedelta(hours=1)).astimezone(BALI)]
    assert how == "forecast" and abs(deg - 90) < 1e-6 and abs(spd - 10.0) < 1e-9, (deg, spd, how)
    assert (h + timedelta(hours=2)).astimezone(BALI) not in w


def test_portal_wind_counts_as_measured():
    h = local_midnight(date(2020, 3, 18)) + timedelta(hours=5)
    po = sensor("portal-wind", source="smoke-test-portal", kind="portal")
    wind(po, h, "wind_direction", 200.0)
    wind(po, h, "wind_speed", 18.0)               # km/h
    deg, spd, how = smoke.wind_rows(cur, h - timedelta(hours=1), h + timedelta(hours=1))[h.astimezone(BALI)]
    assert how == "measured" and abs(deg - 200) < 1e-6 and abs(spd - 5.0) < 1e-9, (deg, spd, how)


def test_measured_km_h_decides_calm():
    h = local_midnight(date(2020, 3, 18)) + timedelta(hours=9)
    wind(sensor("anemometer", local=True), h, "wind_direction", 90.0)
    wind(sensor("anemometer", local=True), h, "wind_speed", 3.0)                     # 3 km/h, 0.83 m/s
    deg, spd, how = smoke.wind_rows(cur, h - timedelta(hours=1), h + timedelta(hours=1))[h.astimezone(BALI)]
    assert how == "measured" and abs(spd - 3.0 / 3.6) < 1e-9
    assert smoke_core.wind_of([(deg, spd)]) == ("calm", None)


def test_model_row_is_not_measured_wind():
    h = local_midnight(date(2020, 3, 18)) + timedelta(hours=6)
    mo = sensor("model-wind", source="smoke-test-model", kind="model")
    wind(mo, h, "wind_direction", 100.0)
    wind(mo, h, "wind_speed", 18.0)
    assert h.astimezone(BALI) not in smoke.wind_rows(cur, h - timedelta(hours=1), h + timedelta(hours=1))


def test_local_and_portal_wind_average_circularly():
    h = local_midnight(date(2020, 3, 18)) + timedelta(hours=7)
    wind(sensor("anemometer", local=True), h, "wind_direction", 350.0)
    wind(sensor("anemometer", local=True), h, "wind_speed", 7.2)
    wind(sensor("portal-wind", source="smoke-test-portal", kind="portal"), h, "wind_direction", 10.0)
    wind(sensor("portal-wind", source="smoke-test-portal", kind="portal"), h, "wind_speed", 14.4)
    deg, spd, how = smoke.wind_rows(cur, h - timedelta(hours=1), h + timedelta(hours=1))[h.astimezone(BALI)]
    assert how == "measured" and (deg < 1 or deg > 359) and abs(spd - 3.0) < 1e-9, (deg, spd)


def test_wind_never_open_meteo():
    d = date(2020, 3, 18)
    h = local_midnight(d) + timedelta(hours=3)
    om = sensor("om", source="forecast-om", kind="model")
    wind(om, h, "fc_wind_direction", 200.0)
    wind(om, h, "fc_wind_speed", 20.0)
    fut = sensor("fcfut", source="forecast-bmkg", kind="model")
    far = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) + timedelta(hours=5)
    wind(fut, far, "fc_wind_direction", 10.0)
    wind(fut, far, "fc_wind_speed", 20.0)
    w = smoke.wind_rows(cur, h - timedelta(hours=1), h + timedelta(hours=1))
    assert h.astimezone(BALI) not in w, w
    assert far.astimezone(BALI) not in smoke.wind_rows(cur, far - timedelta(hours=1), far + timedelta(hours=1)), "a forecast hour not yet reached"


def test_window_longer_than_ninety_days():
    clean()
    first = date(2020, 3, 1)
    seed_air(first, 130, smoke=[(100, 12), (100, 13)])
    now = datetime(2020, 7, 9, 12, tzinfo=BALI)                      # 130 days from 1 March end on 8 July
    n = smoke.write(cur, DECL, now=now)
    days = [r["day"] for r in smoke.rows(cur)]
    want = [(first + timedelta(days=k)).isoformat() for k in range(14, 130)]
    assert n == 116 and days == want, (n, days[:2], days[-2:])
    assert [r["smoke_hours"] for r in smoke.rows(cur) if r["day"] == "2020-06-09"] == [2]


def test_fall_back_hour_has_its_own_wind():
    cur.execute("SET timezone = 'Europe/Madrid'")
    try:
        own = sensor("anemometer-es", local=True)
        d = date(2026, 10, 25)
        first = datetime(2026, 10, 24, 22, tzinfo=timezone.utc)      # 00:00 CEST on the 25th
        cest, cet = first + timedelta(hours=2), first + timedelta(hours=3)     # both read 02:00 on the wall
        wind(own, cest, "wind_direction", 90.0)
        wind(own, cest, "wind_speed", 14.4)
        wind(own, cet, "wind_direction", 270.0)
        wind(own, cet, "wind_speed", 14.4)
        w = smoke.wind_rows(cur, first.astimezone(MADRID), (first + timedelta(hours=25)).astimezone(MADRID))
        a, b = cest.astimezone(MADRID), cet.astimezone(MADRID)
        assert a == b and a.fold == 0 and b.fold == 1, "the two repeated hours read alike on the wall"
        assert round(w[a][0]) == 90 and round(w[b][0]) == 270, (w[a], w[b])
        assert len(w) == 2
    finally:
        cur.execute("SET timezone = 'Asia/Makassar'")
        cur.execute("DELETE FROM readings WHERE sensor_id = %s", (PRE + "anemometer-es",))


def test_fresh_after_a_write_of_yesterday():
    """fresh() reads the newest row under the rule and its made_at, which the database stamps"""
    cur.execute("SELECT (now() AT TIME ZONE 'Asia/Makassar')::date - 1 AS y, now() AS t")
    y, t = (lambda r: (r["y"], r["t"]))(cur.fetchone())
    row = {"day": y, "smoke_hours": 0, "judged_hours": 24, "high_hours": 0, "peak": None, "first_hour": None, "hour_mask": 0,
           "sector": None, "wind": "none", "stations": 3, "distance": "ring", "rule": smoke_core.rule_id()}
    try:
        cur.execute(smoke.UPSERT, row)
        assert smoke.fresh(cur, now=t + timedelta(minutes=5))
        assert not smoke.fresh(cur, now=t + timedelta(minutes=65)), "made over an hour ago"
        cur.execute("UPDATE smoke_days SET rule = 'other' WHERE day = %s", (y,))
        assert not smoke.fresh(cur, now=t), "a row of another rule is not fresh"
    finally:
        cur.execute("DELETE FROM smoke_days WHERE day = %s", (y,))


clean()
try:
    for t in (test_write_then_rows, test_silent_day_inside_the_record_has_a_row, test_write_twice_is_one_row, test_rule_change_rewrites, test_trailing_silent_day_is_read_again, test_old_non_air_reading_does_not_move_the_start, test_wind_prefers_measured,
              test_portal_wind_counts_as_measured, test_measured_km_h_decides_calm, test_model_row_is_not_measured_wind,
              test_local_and_portal_wind_average_circularly, test_wind_never_open_meteo, test_window_longer_than_ninety_days, test_fall_back_hour_has_its_own_wind, test_fresh_after_a_write_of_yesterday):
        t()
        print(f"  ok: {t.__name__}")
finally:
    clean()
    con.close()
