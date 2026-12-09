"""The line of a low point and where it is (app/water.py), without a database.
Run: PYTHONPATH=app python3 tests/test_water_line.py
"""
import os
import sys
import types

sys.path.insert(0, "app")
os.environ.update({"NODE_LAT": "-8.8", "NODE_LON": "115.1"})
import water  # noqa: E402

assert water.line_mm([], []) is None
assert water.line_mm([40, 55], []) is None                      # two Yes days are not three
assert water.line_mm([62, 40, 55], []) == 40                    # the smallest of three
assert water.line_mm([62, 40, 55], [45]) == 40                  # one No day above is allowed
assert water.line_mm([62, 40, 55], [45, 70]) is None            # two No days above: no line
assert water.line_mm([62, 40, 55], [30, 35, 38]) == 40          # No days under the line do not count
assert water.line_mm([40, 40, 40], [40]) == 40                  # a No day at the line is not above it
print("  ok - line_mm")

L = {"lp1": {"yes_days": 3, "needed": 3, "line_mm": 48.0, "no_above": 0},
     "lp2": {"yes_days": 4, "needed": 3, "line_mm": 40.0, "no_above": 1},
     "lp3": {"yes_days": 5, "needed": 3, "line_mm": 40.0, "no_above": 0},
     "lp4": {"yes_days": 2, "needed": 3, "line_mm": None, "no_above": 0}}
assert water.speaks(L) == "lp3"                                  # lowest line, then most Yes days
assert water.speaks({"lp4": L["lp4"]}) is None and water.speaks({}) is None
assert water.speaks({"b": L["lp3"], "a": L["lp3"]}) == "a"       # then the smallest id
print("  ok - speaks")

sys.modules["ground"] = types.SimpleNamespace(middle=lambda lat, lon: (lat, lon))
assert water.where({"id": "a", "lat": -8.8 - 0.0019, "lon": 115.1 - 0.0019}) == (5, 300), water.where(
    {"id": "a", "lat": -8.8 - 0.0019, "lon": 115.1 - 0.0019})
assert water.where({"id": "b", "lat": -8.8 + 0.00018, "lon": 115.1}) == (0, 100)
assert water.where({"id": "c"}) is None
assert water._label({"id": "a", "lat": -8.8 - 0.0019, "lon": 115.1 - 0.0019}, "en") == "south-west, 300 m"
assert water._label({"id": "c"}, "en") == "c"
print("  ok - where")
