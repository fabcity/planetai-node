"""GET /insights on a real database: what the week, the asks and the map say, and what a pack's query may see and do.

Needs RHO_PG_URL, a database with init.sql applied. Everything is written in one transaction that is rolled back.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
url = os.getenv("RHO_PG_URL")
if not url:
    print("SKIP test_insights_pg: no RHO_PG_URL (needs a database with init.sql applied)")
    sys.exit(0)

LAT, LON = -33.012345, -140.067891                     # open ocean, nobody's home
ZONE = ZoneInfo("Asia/Makassar")
GOOD = """insights:
  - {key: zz-heard, at_least: 5, figure: {unit: h, dp: 0}, says: {en: "{value} h", id: "{value} j", es: "{value} h"},
     query: "SELECT count(*) AS value, max(bucket) AS at, count(*) AS n FROM readings_1h WHERE metric = 'pm25'"}
  - {key: zz-top, at_least: 5, figure: {unit: "µg/m³", dp: 1}, says: {en: "{value}", id: "{value}", es: "{value}"},
     query: "SELECT max(value) AS value, max(ts) AS at, count(*) AS n FROM readings WHERE metric = 'pm25'"}
  - {key: zz-warm, at_least: 5, figure: {unit: "°C", dp: 1}, says: {en: "{value}", id: "{value}", es: "{value}"},
     query: "SELECT avg(mean) AS value, max(bucket) AS at, count(*) AS n FROM readings_1h WHERE metric = 'temp'"}
  - {key: zz-ahead, at_least: 1, figure: {unit: m, dp: 1}, says: {en: "{value}", id: "{value}", es: "{value}"},
     query: "SELECT max(value) AS value, max(ts) AS at, count(*) AS n FROM readings WHERE metric = 'fc_zz_tide_m'"}
"""
BAD = """insights:
  - {key: zz-writes, at_least: 1, figure: {unit: "", dp: 0}, says: {en: "x", id: "x", es: "x"},
     query: "SELECT nextval('alerts_id_seq') AS value, now() AS at, 5 AS n"}
  - {key: zz-slow, at_least: 1, figure: {unit: "", dp: 0}, says: {en: "x", id: "x", es: "x"},
     query: "SELECT 1 AS value, now() AS at, 5 AS n FROM pg_sleep(4)"}
  - {key: zz-no-row, at_least: 1, figure: {unit: "", dp: 0}, says: {en: "x", id: "x", es: "x"},
     query: "SELECT 1 AS value, now() AS at, 5 AS n FROM readings WHERE metric = 'zz_nobody_reads_this'"}
  - {key: zz-no-date, at_least: 1, figure: {unit: "", dp: 0}, says: {en: "x", id: "x", es: "x"},
     query: "SELECT 1 AS value, 5 AS n"}
"""
NOSY = """insights:
  - {key: zz-where, at_least: 1, figure: {unit: "", dp: 3}, says: {en: "{value}", id: "{value}", es: "{value}"},
     query: "SELECT max(abs(lat)) AS value, now() AS at, 5 AS n FROM sensors"}
  - {key: zz-asks, at_least: 1, figure: {unit: "", dp: 0}, says: {en: "{value}", id: "{value}", es: "{value}"},
     query: "SELECT count(*) AS value, now() AS at, 5 AS n FROM alerts"}
  - {key: zz-rooms, at_least: 1, figure: {unit: "", dp: 0}, says: {en: "{value}", id: "{value}", es: "{value}"},
     query: "SELECT count(*) AS value, now() AS at, 5 AS n FROM sensors"}
  - {key: zz-sensors, at_least: 1, figure: {unit: "", dp: 0}, says: {en: "{value}", id: "{value}", es: "{value}"},
     query: "SELECT count(*) AS value, max(r.ts) AS at, count(*) AS n FROM readings r JOIN sensors s USING (sensor_id) WHERE s.kind = 'sensor'"}
"""
# Round the names: what Postgres keeps about a column, and the two built-ins that run a query written as text.
SLY = """insights:
  - {key: zz-kept, at_least: 1, figure: {unit: "", dp: 3}, says: {en: "{value}", id: "{value}", es: "{value}"},
     query: "SELECT count(*) AS value, now() AS at, 5 AS n FROM pg_stats WHERE tablename = 'sensors'"}
  - {key: zz-words, at_least: 1, figure: {unit: "", dp: 3}, says: {en: "{value}", id: "{value}", es: "{value}"},
     query: "SELECT count(*) AS value, now() AS at, 5 AS n FROM ts_stat('SELECT to_tsvector(name) FROM pub' || 'lic.sensors')"}
  - {key: zz-swaps, at_least: 1, figure: {unit: "", dp: 3}, says: {en: "{value}", id: "{value}", es: "{value}"},
     query: "SELECT length(ts_rewrite('a'::tsquery, 'SELECT ''a''::tsquery, plainto_tsquery(name) FROM pub' || 'lic.sensors')::text) AS value, now() AS at, 5 AS n"}
"""
shelf = tempfile.TemporaryDirectory()
(Path(shelf.name) / "air-quality").symlink_to(ROOT / "packs/air-quality")       # it has the line and the windows
for name, text in (("zz-good", GOOD), ("zz-bad", BAD), ("zz-nosy", NOSY), ("zz-sly", SLY)):
    d = Path(shelf.name) / name
    d.mkdir()
    (d / "pack.yaml").write_text(f"id: {name}\nname: {name}\ndescription: Invented.\nauthor: nobody, invented\n"
                                 "version: 0.0.1\nkind: data\ndomain: air\nmetrics: []\n")
    (d / "layers.yml").write_text("layers: []\n" + text)
os.environ.setdefault("DATABASE_URL", url)
os.environ.update(PACKS_DIR=shelf.name, NODE_LAT=str(LAT), NODE_LON=str(LON), NODE_TZ="Asia/Makassar")
os.environ.pop("NODE_KIND", None)
import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

import settings  # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {}}
import cells  # noqa: E402
import db  # noqa: E402
import index  # noqa: E402
import insights as N  # noqa: E402
import main  # noqa: E402

con = psycopg.connect(url, row_factory=dict_row)
cur = con.cursor()
main.db = db.db = lambda: nullcontext(con)             # every read happens inside this transaction
cells.home(LAT, LON)
HOUSE, YARD, HUSH = "zz-attic-9931", "zz-gate-2718", "zz-hush-4417"
#          id, source, name, kind, indoor, local
SENSORS = [(HOUSE, "zz-src", "zzatticroom", "sensor", True, True), (YARD, "zz-src", "zz gate", "sensor", False, True),
           (HUSH, "zz-private-src", "zz hush", "sensor", False, True),
           ("zz-tide-cast", "zz-src", "zz tide cast", "model", False, False),
           ("cams-point", "zz-src", "zz air model", "model", False, False)]
for row in SENSORS:
    cur.execute("INSERT INTO sensors (sensor_id, source, name, kind, indoor, local, lat, lon) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)", (*row, LAT, LON))
cur.execute("INSERT INTO channel_roles (source, metric, role, declared_by) "
            "VALUES ('zz-private-src', 'pm25', 'private', 'test')")
cur.execute("SELECT now() AS n")
NOW = cur.fetchone()["n"]                              # the transaction's clock stands still
TOP = NOW.replace(minute=0, second=0, microsecond=0)

rows, DAYS = [], 20
for ago in range(-6, DAYS * 24):
    at = NOW if ago == 0 else TOP - timedelta(hours=ago) + timedelta(minutes=1)
    h = at.astimezone(ZONE).hour
    if ago >= 0:
        if not (h == 3 and 24 <= ago < 48):            # one hour nobody heard
            rows.append((at, YARD, "pm25", 21.0 if h == 7 else 18.0 if h == 20 else 10.0))
        rows.append((at, HUSH, "pm25", 500.0))         # a private channel
        rows.append((at, YARD, "temp", 36.5 if h == 9 else 32.0))
        rows.append((at, HOUSE, "temp", 28.7))
        rows.append((at, HOUSE, "pm25", 600.0))
    rows.append((at, "cams-point", "pm25", 400.0))     # a model, for hours past and to come
    rows.append((at, "zz-tide-cast", "fc_zz_tide_m", 2.5 if ago < 0 else 1.5))
cur.executemany("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, %s, %s, %s)", rows)

RULE = "air-quality/inside_worse_ventilate"
for i, (ago, done) in enumerate([(100, True), (80, True), (60, True), (20, False)]):
    cur.execute("INSERT INTO alerts (ts, rule_id, sensor_id, level, text) VALUES (%s, %s, %s, 'act', 'x') RETURNING id",
                (NOW - timedelta(days=ago) if i < 3 else NOW - timedelta(days=9), RULE, HOUSE))
    n = cur.fetchone()["id"]
    if done:
        cur.execute("INSERT INTO actions (ts, alert_id, stage) VALUES (%s, %s, 'acted')",
                    (NOW - timedelta(days=ago) + timedelta(hours=1), n))
cur.execute("INSERT INTO alerts (ts, rule_id, sensor_id, level, text) VALUES (%s, %s, %s, 'act', 'x')",
            (NOW - timedelta(days=80) + timedelta(hours=9), RULE, HOUSE))        # it came back that same night
for d_ in (4, 6):
    cur.execute("INSERT INTO alerts (ts, rule_id, level, text) VALUES (%s, 'air-quality/zz_other', 'act', 'x') "
                "RETURNING id", (NOW - timedelta(days=d_),))
    cur.execute("INSERT INTO actions (ts, alert_id, stage) VALUES (%s, %s, 'acknowledged')",
                (NOW - timedelta(days=d_) + timedelta(hours=2), cur.fetchone()["id"]))

for f in ("adapter.py", "satellite.py"):               # the place pack's own tables, from its own files
    for ddl in re.findall(r"CREATE TABLE IF NOT EXISTS place_(?:features|runs|buildings_sat) \(.*?\n\);",
                          (ROOT / "packs/place" / f).read_text(), re.S):
        cur.execute(ddl)


def ground(what: str, **more) -> None:
    box = "ST_SetSRID(ST_MakePoint(%s, %s), 4326)"
    for i in range(more["n"]):
        at = (LON + i * 0.001, LAT + more.get("up", 0))
        if what == "map":
            cur.execute(f"INSERT INTO place_features (osm_id, osm_type, kind, tags, geom) VALUES (%s, 'way', 'building', "
                        f"'{{}}', {box})", (9_000_000_000 + i, *at))
        else:
            cur.execute(f"INSERT INTO place_buildings_sat (id, source, geom) VALUES (%s, %s, {box})",
                        ((8 if more.get("up") else 7) * 10**9 + i, more["source"], *at))


def answer(trusted: bool, kind: str | None = None) -> dict:
    os.environ.pop("NODE_KIND", None)
    if kind:
        os.environ["NODE_KIND"] = kind
    main._INDOOR["at"] = 0.0
    try:
        return N.insights(SimpleNamespace(state=SimpleNamespace(share_trusted=trusted), headers={}, client=None))
    finally:
        os.environ.pop("NODE_KIND", None)


warned: list[str] = []
N.log = SimpleNamespace(warning=lambda msg, *args: warned.append(msg % args))
cur.execute("SELECT last_value FROM alerts_id_seq")
SEQ = cur.fetchone()["last_value"]

# ── a home, to a reader the household trusts ────────────────────────────────────
began = time.monotonic()
full = answer(True)
took = time.monotonic() - began
assert set(full) == {"schema", "as_of", "insights"} and full["schema"] == "insights-v0", set(full)
assert abs(datetime.fromisoformat(full["as_of"]) - datetime.now(timezone.utc)) < timedelta(minutes=1)
got = {x["key"]: x for x in full["insights"]}
assert list(got) == ["over-the-line", "street-against-house", "cooler-inside", "asks-answered", "windows-worked",
                     "dust-by-hour", "zz-heard", "zz-top", "zz-warm", "zz-ahead", "zz-rooms", "zz-sensors"], list(got)  # no roofs: no map yet

x = got["over-the-line"]
assert x["figure"]["value"] == 14, ("7 mornings and 7 nights; no private channel and no model", x["figure"])
assert x["says"]["en"] == "Dust passed the line for 14 hours this week, 7 of them at night.", x["says"]
dust = x["draw"]["series"]["dust"]
assert len(dust) == 168 and dust.count(None) == 1 and max(v for v in dust if v is not None) == 21.0
assert datetime.fromisoformat(x["draw"]["start"]) == TOP - timedelta(hours=167), x["draw"]["start"]
x = got["street-against-house"]
assert x["figure"]["value"] == 36.5 and " 28.7° " in x["says"]["en"] and " at 09:00 " in x["says"]["en"], x["says"]
assert got["cooler-inside"]["figure"]["value"] == 3.3, got["cooler-inside"]["figure"]        # 32.0 against 28.7
x = got["asks-answered"]
assert (x["figure"]["value"], x["figure"]["of"]) == (2, 3), x["figure"]
x = got["windows-worked"]
assert (x["figure"]["value"], x["figure"]["of"]) == (2, 3), ("one alert came back the same night", x["figure"])
x = got["dust-by-hour"]
assert x["figure"]["value"] == 7 and round(x["draw"]["series"]["dust"][7], 1) == 21.0, x["figure"]
assert x["from"]["since"] == (TOP - timedelta(hours=DAYS * 24 - 1)).astimezone(ZONE).date().isoformat(), x["from"]
print("  a home, from its own database                        ok")

# ── a pack's query: outside, public, already heard ──────────────────────────────
assert got["zz-top"]["figure"]["value"] == 400, ("the private 500 or the house's 600 got in", got["zz-top"]["figure"])
assert got["zz-heard"]["figure"]["value"] == 959, ("479 from the gate and 480 from the model", got["zz-heard"]["figure"])
assert got["zz-warm"]["figure"]["value"] < 32.5 and got["zz-warm"]["figure"]["value"] > 32.0, \
    ("the house's 28.7 is in no average", got["zz-warm"]["figure"])
assert got["zz-ahead"]["figure"]["value"] == 1.5, ("an hour still to come is not heard yet", got["zz-ahead"]["figure"])
cur.execute("SELECT count(*) AS n FROM sensors WHERE indoor IS NOT TRUE")
assert got["zz-rooms"]["figure"]["value"] == cur.fetchone()["n"], ("only the sensors outside", got["zz-rooms"]["figure"])
assert got["zz-sensors"]["figure"]["value"] == 959, ("the gate's dust and heat", got["zz-sensors"]["figure"])
for key in ("zz-writes", "zz-slow", "zz-no-date", "zz-where", "zz-asks", "zz-kept", "zz-words", "zz-swaps"):
    assert sum(f"insight {key} " in w for w in warned) == 1, (key, warned)
assert not any("zz-no-row" in w for w in warned), "nothing found is not a fault"
assert took < 3.8, (took, "the slow one was stopped after two seconds")
index._ro["missing"] = True                            # a database from before the read-only role
again = answer(True)
index._ro["missing"] = False
assert [x["key"] for x in again["insights"]] == list(got), "without the role nothing else gets in"
cur.execute("SELECT last_value FROM alerts_id_seq")
assert cur.fetchone()["last_value"] == SEQ, "a pack's insight wrote to the database"
cur.execute("SHOW statement_timeout")
assert cur.fetchone()["statement_timeout"] == "0", "the two seconds stay with the pack's query"
cur.execute("SHOW transaction_read_only")
assert cur.fetchone()["transaction_read_only"] == "off"
assert sum("zz-slow" in w for w in warned) == 1, "one warning, however often the page asks"
# insights.py refuses the catalogue by its pg_ names and these schemas by theirs. No other is open to the role a pack's
# query runs as. PostGIS opens topology to everybody.
cur.execute("SELECT count(*) AS n FROM pg_class WHERE relnamespace = 'pg_catalog'::regnamespace AND relname NOT LIKE 'pg\\_%'")
assert cur.fetchone()["n"] == 0, "a table of the catalogue without pg_ in its name"
cur.execute("SELECT nspname FROM pg_namespace WHERE has_schema_privilege('planetai_ro', oid, 'USAGE') ORDER BY 1")
more = {r["nspname"] for r in cur.fetchall()} - {"information_schema", "pg_catalog", "public", "topology"}
assert not more, ("another schema is open", more)
print("  a pack's query: read only, two seconds, public        ok")

# ── the satellite's roofs against the map ───────────────────────────────────────
ground("sat", source="open_buildings_v3", n=5)
ground("sat", source="zz-other-source", n=3, up=0.01)
cur.execute("INSERT INTO place_runs (run_at, radius_m, n_features, source) VALUES (%s, 1000, 3, 'x')",
            (NOW - timedelta(days=12),))
assert "roofs-missing" not in {x["key"] for x in answer(True)["insights"]}, "with no map, no roof is missing from it"
ground("map", n=3)
x = {x["key"]: x for x in answer(True)["insights"]}["roofs-missing"]
assert (x["figure"]["value"], x["figure"]["of"], x["figure"]["model"]) == (2, 5, True), x["figure"]
assert x["from"]["since"] == (NOW - timedelta(days=12)).astimezone(ZONE).date().isoformat() and \
    x["from"]["status"] == "on_time", x["from"]
# The place pack keeps shapes past its radius to draw them and marks them as not counted. A roof out there is not in the
# sentence, and a building out there does not put a roof on the map.
cur.execute("UPDATE place_buildings_sat SET counted = FALSE WHERE id = %s", (7 * 10**9 + 4,))
x = {x["key"]: x for x in answer(True)["insights"]}["roofs-missing"]
assert (x["figure"]["value"], x["figure"]["of"]) == (1, 4), x["figure"]
cur.execute("UPDATE place_features SET counted = FALSE WHERE osm_id = %s", (9_000_000_000,))
x = {x["key"]: x for x in answer(True)["insights"]}["roofs-missing"]
assert (x["figure"]["value"], x["figure"]["of"]) == (2, 4), x["figure"]
cur.execute("UPDATE place_features SET counted = FALSE")
assert "roofs-missing" not in {x["key"] for x in answer(True)["insights"]}, "no counted building is no map"
# A node that has updated and not fetched yet has no such column, and counts all it holds.
cur.execute("ALTER TABLE place_buildings_sat DROP COLUMN counted")
cur.execute("ALTER TABLE place_features DROP COLUMN counted")
x = {x["key"]: x for x in answer(True)["insights"]}["roofs-missing"]
assert (x["figure"]["value"], x["figure"]["of"]) == (2, 5), x["figure"]
print("  the roofs that are not on the map                     ok")

# ── the same home to a stranger, and a community node ───────────────────────────
shared = answer(False)
keys = [x["key"] for x in shared["insights"]]
assert keys == ["over-the-line", "asks-answered", "windows-worked", "roofs-missing", "dust-by-hour",
                "zz-heard", "zz-top", "zz-warm", "zz-ahead", "zz-rooms", "zz-sensors"], keys
text = json.dumps(shared, ensure_ascii=False)
for word in ("28.7", "28,7", "street-against", "cooler-inside", '"house"', "indoor", "token"):
    assert word not in text, (word, "a stranger is told nothing of the two that read the inside")
os.environ["NODE_KIND"] = "home"
assert "house" not in N.facts(cur, False, NOW), "a stranger's facts do not hold it either"
for trusted in (True, False):
    keys = [x["key"] for x in answer(trusted, "community")["insights"]]
    assert keys == ["over-the-line"] + (["windows-worked"] if trusted else []) + \
        ["roofs-missing", "dust-by-hour", "zz-heard", "zz-top", "zz-warm", "zz-ahead", "zz-rooms", "zz-sensors"], (trusted, keys)
print("  a stranger, and a community node                      ok")

# ── what no answer holds ────────────────────────────────────────────────────────
for a in (full, shared, answer(True), answer(True, "community")):
    text = json.dumps(a, ensure_ascii=False)
    for sid, src, name, *_ in SENSORS:
        assert sid not in text and name not in text and src not in text, sid
    for n in (LAT, LON):
        assert str(abs(n))[:6] not in text, "a coordinate"
print("  no sensor and no coordinate                           ok")
con.rollback()
con.close()
print("ok")
