"""What the foot of Now asks: the days ahead, what the node said about its own readings, and one layer's last day.

The node's own code answers here. A layer's hours come from the capture. The forecast is made up, hour by hour, and is
placed in the open ocean. What the node said is worked out from the made-up week that tests/test_insights.py reads.
"""
from __future__ import annotations

import importlib.util
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import hours
import insights
import issues
import layers
import packs
import preview

ROOT = Path(__file__).resolve().parents[2]
KIND = os.environ.get("NODE_KIND", "home")
TZ = "Asia/Makassar"
SEA = {"lat": -21.5, "lon": 80.3}
SNAP = preview.snapshot(preview.DEFAULT)
NOW = datetime.fromisoformat(SNAP["as_of"])
OM, CAMS, MARINE = "forecast-om", "forecast-cams", "forecast-marine"


def _plain(x):
    return json.loads(json.dumps(x, default=str))


class Capture:
    """The three questions a layer's hours put to the database, answered from the capture."""

    def execute(self, sql: str, args=()):
        if "FROM readings_1h" in sql:
            first, last, metrics, *one = args
            self.rows = [r | {"bucket": at} for r in SNAP["readings_1h"]
                         if first <= (at := datetime.fromisoformat(r["bucket"])) <= last and r["metric"] in metrics
                         and (not one or r["sensor_id"] == one[0]) and r.get("kind") not in ("peer", "facility")]
        elif "FROM sensors s CROSS JOIN" in sql:
            self.rows = [{"sensor_id": o["sensor_id"], "metric": o["metric"], "value": o["value"],
                          "ts": datetime.fromisoformat(o["ts"]), "kind": o.get("kind") or "sensor", "cadence": o.get("cadence"),
                          "nc": (o.get("meta") or {}).get("licence") == "non-commercial"}
                         for o in SNAP["observations"] if o.get("value") is not None and o.get("ts") and o["metric"] in args[0]]
        else:
            self.rows = [{"indoor": bool(o.get("indoor")), "cadence": o.get("cadence")}
                         for o in SNAP["observations"] if o["sensor_id"] == args[0]][:1]

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


def layer_hours(q: dict) -> dict | None:
    told, cur = packs.manifests(), Capture()
    layer = hours.find(cur, q["key"][0], layers.load(told), SNAP["issues"], NOW, TZ, True, told)
    return layer and _plain(hours.day(cur, layer, NOW, TZ, True))


def _days():
    spec = importlib.util.spec_from_file_location("nx_forecast_days", ROOT / "packs/forecast/days.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _made_up() -> list[dict]:
    """The 72 hours after this one: warm afternoons, dust in the evening, rain late today, the sea coming up."""
    first = NOW.replace(minute=0, second=0, microsecond=0)
    at = [first + timedelta(hours=i) for i in range(1, 73)]
    warm, dusty = range(10, 17), range(19, 22)
    says = {OM: {"fc_temp": lambda i, h: 26 + (7 if h in warm else 0), "fc_humidity": lambda i, h: 65 if h in warm else 75,
                 "fc_wind_gusts": lambda i, h: 18 + i % 9 * 3, "fc_wind_speed": lambda i, h: 9 + i % 9,
                 "fc_wind_direction": lambda i, h: 120, "fc_rain": lambda i, h: 3 if h in (16, 17, 18) and i < 30 else 0},
            CAMS: {"fc_pm25": lambda i, h: 30 if h in dusty else 6},
            MARINE: {"fc_wave_m": lambda i, h: round(0.9 + i / 90, 2)}}
    return [{"sensor_id": sid, "ts": t.astimezone(timezone.utc).isoformat(), "metric": m, "value": float(f(i, t.hour))}
            for sid, them in says.items() for m, f in them.items() for i, t in enumerate(at)]


def forecast(q: dict) -> dict | None:
    if "forecast" not in {d.name for d in packs._enabled()}:
        return None                                # the pack is off, so the node has no such address
    got = (NOW - timedelta(hours=2)).astimezone(timezone.utc).isoformat()
    who = [{"sensor_id": sid, "name": name, **SEA, "meta": {"cell": cell, "fetched": got, "issued": None, "km_from_node": 0.0}}
           for sid, name, cell in ((OM, "Open-Meteo forecast", "own"), (CAMS, "Open-Meteo CAMS air forecast", "own"),
                                   (MARINE, "Open-Meteo Marine forecast", "sea"))]
    lines = {k: {"value": d["line"]["value"], "unit": d["line"].get("unit", d.get("unit")), "dp": d.get("dp", 0),
                 "name": d.get("name")} for k in ("air", "heat") if (d := issues.load().get(k)) and d.get("line")}
    rules = [{"key": "swell", "label": {"en": "Big swell", "id": "Ombak besar", "es": "Big swell"}, "line": 2.5, "unit": "m",
              "sources": [MARINE], "crosses": []}] if KIND == "community" else []
    return _plain(_days().answer(who=who, rows=_made_up(), issue_lines=lines, ahead=[], tz=TZ, now=NOW, point=SEA,
                                 hours=int(q.get("hours", ["24"])[0]), openmeteo=True, coast=True, rules=rules))


def said(q: dict) -> dict:
    if not packs._enabled():
        return {"schema": "insights-v0", "as_of": NOW.isoformat(), "insights": []}                    # so a page with nothing said is looked at too
    text = (ROOT / "tests/test_insights.py").read_text()
    week: dict = {"__file__": str(ROOT / "tests/test_insights.py"), "__name__": "nx_week"}
    exec(compile(text[:text.index("def said(")], "test_insights.py", "exec"), week)       # noqa: S102, its made-up week
    return _plain({"schema": "insights-v0", "as_of": NOW.isoformat(), "insights": insights.build(week["FACTS"], KIND, week["NOW"], week["TZ"])})


def predict(q: dict) -> dict:
    return {"state": "off", "model": None, "origin": NOW.date().isoformat(), "rows": []}


ROUTES = {"/forecast": forecast, "/insights": said, "/predict": predict, "/layers/{key}/hours": layer_hours}
