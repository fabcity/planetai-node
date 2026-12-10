"""Smoke arriving at the cell on a real database: arriving.look over a seeded ring, the SQL's own filters, and the
adapter's once-an-hour guard.

Makes its own rows (sensor ids start `arriving-test-`, sources `arriving-test-src`) and removes them before and after
every test. outdoor() reads whatever pm25 the database holds, so this wants a throwaway Postgres.
Needs a Postgres at RHO_PG_URL; without it the suite skips.
"""
import importlib.util
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - smoke arriving on a real database skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("PACKS_DIR", "packs")
sys.path.insert(0, os.path.join(ROOT, "app"))
sys.path.insert(0, os.path.join(ROOT, "packs/fire"))
import ground  # noqa: E402
import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

_spec = importlib.util.spec_from_file_location("fire_adapter", os.path.join(ROOT, "packs", "fire", "adapter.py"))
A = importlib.util.module_from_spec(_spec)
sys.modules["fire_adapter"] = A
_spec.loader.exec_module(A)
A._pack("smoke_core")
A._pack("arriving_core")
arriving = A._pack("arriving")
smoke = A._pack("smoke")

BALI = ZoneInfo("Asia/Makassar")
NOW = datetime(2020, 3, 16, 14, 30, tzinfo=BALI)
TOP = NOW.replace(minute=0)
MID = ground.middle(-8.8, 115.1)
PRE = "arriving-test-"
con = psycopg.connect(url, autocommit=True, row_factory=dict_row, options="-c timezone=Asia/Makassar")
cur = con.cursor()


def clean():
    cur.execute("DELETE FROM readings_1h_done WHERE sensor_id LIKE 'arriving-test-%'")
    cur.execute("DELETE FROM readings WHERE sensor_id LIKE 'arriving-test-%'")
    cur.execute("DELETE FROM sensors WHERE sensor_id LIKE 'arriving-test-%'")
    cur.execute("DELETE FROM channel_roles WHERE source LIKE 'arriving-test-%'")


def sensor(sid, lat, lon, source="arriving-test-src", indoor=False, local=False):
    cur.execute("INSERT INTO sensors (sensor_id, source, name, lat, lon, indoor, local, kind) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, 'sensor')",
                (PRE + sid, source, sid, lat, lon, indoor, local))
    return sid


def seed(sid, newest):
    """Fifteen days of 10 µg/m³ an hour up to TOP, and `newest` in the TOP bucket itself."""
    rows = []
    b = TOP - timedelta(days=15)
    while b <= TOP:
        v = newest if b == TOP else 10.0
        rows.append((b.astimezone(timezone.utc), PRE + sid, "pm25", v, v, v, 12))
        b += timedelta(hours=1)
    cur.executemany("INSERT INTO readings_1h_done (bucket, sensor_id, metric, mean, min, max, n) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)", rows)


def ring():
    for i in range(4):
        seed(sensor(f"ring{i}", MID[0], MID[1] + 0.001 * i), 10.0)


def wind(deg):
    """One local kit's hour: a direction and a speed, five minutes into the TOP hour."""
    own = PRE + sensor("anemometer", MID[0], MID[1], local=True)
    ts = TOP + timedelta(minutes=5)
    for metric, value in (("wind_direction", deg), ("wind_speed", 10.8)):
        cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, %s, %s, %s) "
                    "ON CONFLICT DO NOTHING", (ts, own, metric, value))


def run():
    return arriving.look(cur, MID[0], MID[1], smoke, A.km, A.bearing, A.upwind, NOW)


def m(rows):
    return {metric: value for _ts, _sensor, metric, value in rows}


def test_upwind_rise():
    ring()
    seed(sensor("nw", MID[0] + 0.02, MID[1] - 0.02), 60.0)
    wind(315.0)
    sensors, rows = run()
    assert len(sensors) == 1 and sensors[0]["sensor_id"] == "smoke-local", sensors
    got = m(rows)
    assert got == {"smoke_local": 1.0, "smoke_local_sector": 7.0, "smoke_local_pm25": 10.0,
                   "smoke_local_km_from": 2.0, "smoke_local_km_to": 5.0}, got
    assert all(r[1] == "smoke-local" for r in rows), "a station is never named"


def test_wind_the_other_way():
    ring()
    seed(sensor("nw", MID[0] + 0.02, MID[1] - 0.02), 60.0)
    wind(135.0)
    got = m(run()[1])
    assert got == {"smoke_local": 0.0}, got


def test_indoor_station_is_not_read():
    ring()
    seed(sensor("nw", MID[0] + 0.02, MID[1] - 0.02, indoor=True), 60.0)
    wind(315.0)
    got = m(run()[1])
    assert got == {"smoke_local": 0.0}, got


def test_private_station_is_not_read():
    ring()
    seed(sensor("nw", MID[0] + 0.02, MID[1] - 0.02, source="arriving-test-priv"), 60.0)
    cur.execute("INSERT INTO channel_roles (source, metric, role, comparable, declared_by) "
                "VALUES (%s, %s, %s, %s, %s)", ("arriving-test-priv", "pm25", "private", False, "test"))
    wind(315.0)
    got = m(run()[1])
    assert got == {"smoke_local": 0.0}, got


def test_nothing_outdoor_writes_nothing():
    assert run() == ([], []), "nothing to judge on, so nothing is written"


def test_once_an_hour():
    with tempfile.TemporaryDirectory() as out:
        os.environ["PACK_OUT"] = out
        os.environ["DATABASE_URL"] = url
        os.environ["NODE_LAT"] = "-8.8"
        os.environ["NODE_LON"] = "115.1"
        ring()
        seed(sensor("nw", MID[0] + 0.02, MID[1] - 0.02), 60.0)
        wind(315.0)
        first = A._smoke(NOW)
        assert m(first[1])["smoke_local"] == 1.0, m(first[1])
        assert A._smoke(NOW + timedelta(minutes=10)) == ([], []), "the same clock hour looks once"
        third = A._smoke(NOW + timedelta(hours=1))
        assert third[1], "the next clock hour looks again"


def test_a_failing_read_returns_nothing():
    with tempfile.TemporaryDirectory() as out:
        os.environ["PACK_OUT"] = out
        os.environ["DATABASE_URL"] = "postgresql://nobody:x@127.0.0.1:1/none?connect_timeout=2"
        assert A._smoke(NOW) == ([], []), "no database, no smoke, and no raise"


TESTS = (test_upwind_rise, test_wind_the_other_way, test_indoor_station_is_not_read,
         test_private_station_is_not_read, test_nothing_outdoor_writes_nothing, test_once_an_hour,
         test_a_failing_read_returns_nothing)

try:
    for t in TESTS:
        clean()
        t()
        print(f"  ok: {t.__name__}")
finally:
    clean()
    con.close()
