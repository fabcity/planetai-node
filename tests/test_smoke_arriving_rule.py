"""Replay of fire/smoke_local_arriving: what it says when smoke is arriving around the house."""

import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("PACKS_DIR", str(ROOT / "packs"))
os.environ.setdefault("PACKS_ENABLED", "")

import feeds
import packs

try:
    import trustdb
except ImportError:
    print("  - smoke arriving rule replay skipped (pip install duckdb)")
    sys.exit(0)

WITA = dt.timezone(dt.timedelta(hours=8))
AT = dt.datetime(2026, 12, 8, 14, 0, tzinfo=WITA)
RULE = trustdb.rules("fire")["smoke_local_arriving"]
WHO = [("smoke-local", "smoke-local", "Smoke arriving", None, None, False, False, "model")]
ACT_WORDS = re.compile(r"close|shut|tutup|keep|stay", re.IGNORECASE)


def replay(rows, at=AT, alerts=()):
    r = dict(RULE)
    r["sql"] = r["sql"].replace("json_build_object(", "json_object(")
    node = trustdb.Node(rows, WHO, tz="Asia/Makassar")
    node.con.execute("CREATE TABLE alerts (ts TIMESTAMPTZ, rule_id TEXT, sensor_id TEXT, level TEXT, text TEXT)")
    for ts, rid in alerts:
        node.con.execute("INSERT INTO alerts VALUES (?, ?, 'x', 'warn', 't')", (ts, rid))
    out = node.run(r, at)
    for o in out:
        for k in ("line", "act_line"):
            if isinstance(o.get(k), str):
                o[k] = json.loads(o[k])
    return out


def look(flag, sector=None, km=None, pm25=None, ago_min=10):
    """One look of the derived sensor: flag, and the metrics that come with it."""
    ts = AT - dt.timedelta(minutes=ago_min)
    rows = [(ts, "smoke-local", "smoke_local", float(flag))]
    if sector is not None:
        rows.append((ts, "smoke-local", "smoke_local_sector", float(sector)))
    if km is not None:
        rows.append((ts, "smoke-local", "smoke_local_km_from", float(km[0])))
        rows.append((ts, "smoke-local", "smoke_local_km_to", float(km[1])))
    if pm25 is not None:
        rows.append((ts, "smoke-local", "smoke_local_pm25", float(pm25)))
    return rows


def test_rule_shape():
    found = [r for r in packs.load_rules() if r["id"] == "fire/smoke_local_arriving"]
    assert len(found) == 1, "no fire/smoke_local_arriving in packs/fire/rules.yml"
    rule = found[0]
    assert rule["level"] == "warn"
    assert rule["cooldown_minutes"] == 1440
    assert not rule.get("feed_only"), "the rule must post, not only feed"
    assert rule["feed"]["name"] == "air"
    assert "metric" not in rule["feed"], "the row's sensor is derived, so no metric key"
    air = [f for f in feeds.FEEDS if f["name"] == "air"]
    assert len(air) == 1, "no air feed in feeds.FEEDS"
    assert "fire/smoke_local_arriving" in air[0]["urgent"], "the air feed does not carry the rule"


def test_line_with_sector():
    out = replay(look(1, sector=7, km=(2, 5), pm25=48))
    assert len(out) == 1, out
    row = out[0]
    assert row["sensor_id"] == "smoke-local"
    assert row["pm25"] == 48
    assert row["line"]["en"] == "Smoke to the north-west, 2 to 5 km. The wind is bringing it this way."
    assert row["line"]["id"] == "Asap di sebelah barat laut, 2 sampai 5 km. Angin membawanya ke sini."
    assert row["line"]["es"] == "Humo al noroeste, a entre 2 y 5 km. El viento lo trae hacia aquí."
    assert row["act_line"]["en"] == (
        "Shut the windows and doors on that side, and run the purifier if you have one.")


def test_line_unclear():
    out = replay(look(1, sector=-1))
    assert len(out) == 1, out
    row = out[0]
    assert row["pm25"] is None
    assert row["line"]["en"] == "Smoke nearby, direction not clear."
    assert row["line"]["id"] == "Ada asap di sekitar sini, arahnya belum jelas."
    assert row["line"]["es"] == "Humo cerca, sin dirección clara."
    assert row["act_line"]["en"] == "Shut the windows and doors, and run the purifier if you have one."


def test_zero_says_nothing():
    rows = replay(look(0))
    assert rows == [], rows


def test_old_set_says_nothing():
    rows = replay(look(1, sector=3, km=(4, 9), ago_min=180))
    assert rows == [], rows


def test_silent_after_satellite_rule():
    assert len(replay(look(1, sector=2, km=(1, 3)))) == 1
    today = AT - dt.timedelta(hours=2)
    for rid in ("fire/smoke_arriving", "fire/fire_upwind_near"):
        rows = replay(look(1, sector=2, km=(1, 3)), alerts=[(today, rid)])
        assert rows == [], (rid, rows)
    yesterday = AT - dt.timedelta(hours=20)
    out = replay(look(1, sector=2, km=(1, 3)), alerts=[(yesterday, "fire/smoke_arriving")])
    assert len(out) == 1, out


def test_feed_strings_hold_no_act():
    for lang in ("en", "id"):
        assert not ACT_WORDS.search(RULE["feed"][lang]), RULE["feed"][lang]
    out = replay(look(1, sector=7, km=(2, 5))) + replay(look(1, sector=-1))
    for row in out:
        for lang in ("en", "id", "es"):
            assert not ACT_WORDS.search(row["line"][lang]), row["line"][lang]


def test_no_bearing_in_row():
    row = replay(look(1, sector=7, km=(2, 5)))[0]
    assert sorted(row.keys()) == ["act_line", "line", "pm25", "sensor_id"], sorted(row.keys())
    assert row["sensor_id"] == "smoke-local"


def main():
    names = [n for n in list(globals()) if n.startswith("test_")]
    for name in names:
        globals()[name]()
        print("ok  " + name)
    print(str(len(names)) + " tests")


if __name__ == "__main__":
    main()
