"""terrain/water_before_storm: the rain feed says when forecast rain reaches a low point's line.

The shape of the rule is checked without a database. Its SQL is then replayed in DuckDB over readings written as the
terrain adapter writes them (tests/trustdb.py), with now() pinned to the instant being replayed. `json_build_object(`
is swapped for `json_object(` in the replay only, as test_feed_rules does.

    PYTHONPATH=app python3 tests/test_storm_rule.py
"""
import datetime as dt
import json
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("PACKS_DIR", str(ROOT / "packs"))
os.environ.setdefault("PACKS_ENABLED", "")
os.environ.update({"NODE_LAT": "-8.8", "NODE_LON": "115.1"})

import feeds  # noqa: E402
import packs  # noqa: E402
import water  # noqa: E402

RID = "terrain/water_before_storm"
LOADED = {r["id"]: r for r in packs.load_rules()}
rule = LOADED.get(RID)
assert rule, f"{RID} is not loaded"
assert rule.get("feed_only") is True and rule.get("level") == "info" and rule.get("cooldown_minutes") == 1440, rule
assert rule["feed"]["name"] == "rain" and "rain" in feeds.names()
assert feeds.OVER_CAP == {"rain": {RID}}, feeds.OVER_CAP
assert RID not in feeds.URGENT.get("rain", ()), "the storm line is held in quiet hours like any other"
import re  # noqa: E402
holes = {lang: set(re.findall(r"\{(\w+)", rule["feed"][lang])) for lang in ("en", "id")}
assert holes["en"] == holes["id"] == {"mm", "m", "dir", "days"}, holes
SAID = "Worth clearing the drain before it rains."
for rid, r in LOADED.items():
    for key in ("feed", "community", "message"):
        text = json.dumps(r.get(key) or "", ensure_ascii=False)
        assert (SAID in text) == (rid == RID and key == "feed"), (rid, key)
assert "Once a day at most, and once before a storm" in str(feeds.catalogue()), "the rain feed says when"
print("ok  the rule loads and is shaped as asked")

# The fixture's answers: Yes days of 62, 40 and 55 mm at lp2, one No day of 45 mm. lp2 lies south-west at 300 m.
LINE = water.line_mm([62, 40, 55], [45])
assert LINE == 40
sys.modules["ground"] = types.SimpleNamespace(middle=lambda lat, lon: (lat, lon))
SECTOR, METRES = water.where({"id": "lp2", "lat": -8.8 - 0.0019, "lon": 115.1 - 0.0019})
assert (SECTOR, METRES) == (5, 300)

try:
    import trustdb
except ImportError:
    print("  - storm rule replay skipped (pip install duckdb)")
    sys.exit(0)

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 12, 9, 0, 0, tzinfo=UTC)
# what fetch writes for terrain-point
WHO = [("terrain-point", "terrain", "Ground within 5 km (Copernicus DEM GLO-30, 31 m)", -8.8, 115.1, False, False, "model")]
RAIN = [12, 38] + [41] * 7 + [44] * 5 + [22, 43, 43]      # hour 2 is the first 41; hours 2 to 15 are above the line
GAP = {9, 10, 11}                                           # three hours with no rows in the middle of the run


def at_hour(h):
    return T0 + dt.timedelta(hours=h)


def readings(line=True, upto=None):
    rows = []
    for h, mm in enumerate(RAIN):
        if h in GAP or (upto is not None and h > upto):
            continue
        rows.append((at_hour(h), "terrain-point", "rain_24h_mm", float(mm)))
        if line:
            rows += [(at_hour(h), "terrain-point", "water_line_mm", float(LINE)),
                     (at_hour(h), "terrain-point", "water_line_days", 3.0),
                     (at_hour(h), "terrain-point", "water_line_sector", float(SECTOR)),
                     (at_hour(h), "terrain-point", "water_line_m", float(METRES))]
    return rows


RULE = dict(trustdb.rules("terrain")["water_before_storm"])
RULE["sql"] = RULE["sql"].replace("json_build_object(", "json_object(")


def run(rows, now):
    return trustdb.Node(rows, WHO).run(RULE, now)


rows = readings()
assert run(rows, at_hour(1)) == [], "38 mm is under the 40 mm line"
first = run(rows, at_hour(2))
assert len(first) == 1, first
row = first[0]
assert row["sensor_id"] == "terrain-point" and row["mm"] == 41 and row["days"] == 3 and row["m"] == 300, row
dirs = json.loads(row["dir"]) if isinstance(row["dir"], str) else row["dir"]
assert dirs["en"] == "south-west" and dirs["id"] == "barat daya", dirs
for h in range(2, 8):                                       # the first six hours of the run
    assert len(run(rows, at_hour(h) + dt.timedelta(minutes=20))) == 1, h
assert run(rows, at_hour(8)) == [], "hour 7 of the run is past six hours"
assert run(rows, at_hour(12)) == [], "after the gap the same storm stays quiet"
assert run(rows, at_hour(14)) == [], "the dip is under the line"
again = run(rows, at_hour(15))
assert len(again) == 1 and again[0]["mm"] == 43, again      # a new storm
print("ok  one storm, one row for its first six hours, and a new storm after a dip")

assert run(readings(line=False), at_hour(3)) == [] and run(readings(line=False), at_hour(15)) == [], "no line yet"
assert run(readings(upto=3), at_hour(3) + dt.timedelta(hours=2, minutes=30)) == [], "rain older than 2 hours says nothing"
print("ok  no line, no row; old rain, no row")

# the feed line, filled from the first row
want = ("\U0001F327️ 41 mm of rain forecast in the next 24 hours.\n"
        "Water stood at the low point 300 m to the south-west on 3 days like this. "
        "Worth clearing the drain before it rains.")
got = feeds._fill(rule["feed"]["en"], {**row, "dir": dirs})
assert got == want, got
assert "{" not in feeds._fill(rule["feed"]["id"], {**row, "dir": dirs})
print("ok  the feed line")
print("storm rule: fires once at the start of a storm that reaches the line, and is quiet otherwise")
