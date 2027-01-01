"""The answers the two reports ask for: the week, the place's reading, the smoke days.

Every figure here is made up. No figure here was measured anywhere. The week is the one the
visual gate draws (`tests/visual/weekly-fixture.json`), so the page is looked at and measured on
the same numbers.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

_WEEK = Path(__file__).resolve().parents[2] / "tests" / "visual" / "weekly-fixture.json"


def _weekly(query: dict) -> dict:
    """The bare week until a sensor is picked, then the picked one, as the node answers."""
    held = json.loads(_WEEK.read_text(encoding="utf-8"))
    return held["picked" if any(query.get("sensors", [])) else "bare"]


def _reading(_query: dict) -> dict:
    """A reading the node wrote from its own rules, with no model."""
    return {
        "facts_at": "2026-12-30T06:10:00+08:00",
        "rules": {
            "sections": [
                {"id": "region", "heading": "The region it belongs to", "lines": [
                    "Water here runs to the sea within four kilometres.",
                    "The hills to the north hold the nearest forest."]},
                {"id": "land", "heading": "What the land allows", "lines": [
                    "Trees cover 31% of the ground and roofs 18%."]},
                {"id": "needs", "heading": "What people here need", "lines": [
                    "Shade on the walk to the market, which has none for 600 metres."]},
                {"id": "system", "heading": "How the place behaves", "lines": [
                    "Fine dust rises after sunset and clears by nine in the morning."]},
                {"id": "street", "heading": "The life of the street", "lines": []},
            ],
            "avenues": [
                {"id": "shade", "layer_key": "green", "title": "Shade the walk to the market",
                 "layer": "Streets", "action": "Experiment",
                 "why": "The walk has no tree for 600 metres and the afternoon is the hottest hour.",
                 "first_step": "Plant four trees on the south side and read the heat for a month.",
                 "signal": "heat as felt at three in the afternoon", "with": "the market's stallholders"},
                {"id": "rain", "layer_key": "water", "title": "Keep the rain that falls on the roofs",
                 "layer": "Water", "action": "Build",
                 "why": "Roofs cover 18% of the ground and the drains fill in an hour.",
                 "first_step": "Put one tank under the largest roof and count its litres.",
                 "signal": "litres kept in a month"},
            ],
            "blind": [
                {"what": "How loud the street is", "command": "add a sensor that hears noise"},
                {"what": "What grows in the gardens", "command": "count it with the neighbours"},
            ],
        },
        "written": None,
        "written_at": None,
        "by": "node",
        "state": "none",
        "refused": None,
        "credits": ["© OpenStreetMap contributors, ODbL", "Made up for this preview"],
        "can_write": True,
    }


def _smoke(_query: dict) -> dict:
    """Seven weeks of days, five of them smoke days and three nobody heard."""
    first = date(2026, 11, 12)
    smoke, unheard = {3, 4, 17, 30, 41}, {9, 10, 26}
    days = []
    for n in range(49):
        state = "smoke" if n in smoke else "unheard" if n in unheard else "clear"
        days.append({"day": (first + timedelta(days=n)).isoformat(), "state": state,
                     "smoke_hours": 5 if state == "smoke" else 0, "arriving": False})
    months = []
    for month in ("2026-11", "2026-12"):
        mine = [d["state"] for d in days if d["day"].startswith(month)]
        months.append({"month": month, **{s: mine.count(s) for s in ("smoke", "clear", "unheard")}})
    return {
        "schema": "smoke-days-v0", "starts": days[0]["day"], "from": days[0]["day"],
        "to": days[-1]["day"], "days": days, "months": months,
        "hours": [0, 0, 0, 0, 0, 0, 1, 2, 1, 0, 0, 0, 0, 0, 0, 0, 1, 3, 5, 6, 4, 2, 1, 0],
        "sectors": {"n": 3, "ne": 1, "e": 6, "se": 9, "s": 4, "sw": 1, "w": 0, "nw": 0,
                    "calm": 2, "mixed": 1, "none": 0},
        "rule": {"line": 35, "ratio": 2, "hours": 3, "stations": 3},
        "high": 4, "arriving": None,
    }


ROUTES: dict[str, Callable[[dict], dict | None]] = {
    "/weekly": _weekly,
    "/place/reading": _reading,
    "/smoke": _smoke,
}
