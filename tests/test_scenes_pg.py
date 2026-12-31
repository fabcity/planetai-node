"""The scenes GET /wall sends: the figures the Wall's page draws today, one more for each new pack, and nothing
private for a stranger.

The first part hands figures to app/scenes.py and holds them against what the page's own story works out from the
same ones. The second runs the route on a real database. Needs a Postgres with init.sql applied and PostGIS, at
RHO_PG_URL (CI's lint job starts one); without it the suite skips. One transaction, rolled back: nothing stays. The
place, the sensors and the figures are all made up.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_scenes_pg.py
"""
import os
import sys
import time

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - scenes of the Wall on a real database skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
import copy  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
from contextlib import nullcontext  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
LAT, LON = -33.012345, -140.067891                     # open ocean; nobody lives there
os.environ.setdefault("DATABASE_URL", url)
os.environ.update(PACKS_DIR=str(ROOT / "packs"), NODE_LAT=str(LAT), NODE_LON=str(LON), NODE_TZ="UTC",
                  PACK_OUT="/nonexistent")
import h3  # noqa: E402
import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

import settings  # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {}}
import layers  # noqa: E402
import main  # noqa: E402
import scenes  # noqa: E402
import wall  # noqa: E402
from issues import engine  # noqa: E402

NOW = datetime.now(timezone.utc)
HOUSE = re.compile(r"\b(house|household|rumah|casa)\b", re.I)


def by_k(out):
    return {s["k"]: s for s in out}


def shaped(out):
    for s in out:
        assert set(s) == {"k", "hue", "title", "figure", "word", "says", "src", "at", "layers", "data"}, (s["k"], sorted(s))
        assert s["hue"].startswith("--d-"), s["hue"]
        assert s["word"] in ("live", "partial", "model", "cached", "example"), (s["k"], s["word"])
        assert set(s["figure"]) == {"value", "unit"} and s["figure"]["value"] is not None, s
        for field in ("title", "says", "src"):
            assert set(s[field]) == {"en", "id", "es"}, (s["k"], field, s[field])
            # a pack's own scene has its name in the title and no other source to give
            assert all(s[field].values()) or (field == "src" and s["k"].startswith(("issue-", "section-"))), (s["k"], field)
        for x in s["layers"]:
            assert set(x) == {"key", "figure", "state", "at", "when"}, x
        drawn(s)


SHAPES = {"hours": {"hours", "places", "line", "unit"}, "rings": {"places", "line", "unit", "date"},
          "week": {"places", "line", "unit"}, "fill": {"places", "line", "unit"}, "parts": {"parts"},
          "rose": {"sector", "parts"}, "dots": {"dots", "line"}}


def words(label):
    assert set(label) == {"en", "id", "es"} and all(label.values()), label


def drawn(s):
    """What the page draws a scene from: one of the shapes, or nothing."""
    d = s["data"]
    if d is None:
        return
    assert set(d) == {"shape"} | SHAPES[d["shape"]], (s["k"], sorted(d))
    for p in d.get("places") or []:
        words(p["label"])
    for p in d.get("parts") or []:
        assert set(p) == {"figure", "label"} and p["figure"]["value"] is not None, (s["k"], p)
        words(p["label"])
    for dot in d.get("dots") or []:
        assert set(dot) == {"value", "over", "ringed"} and dot["value"] is not None, (s["k"], dot)


def figures(s):
    return [(p["figure"]["value"], p["figure"]["unit"]) for p in s["data"]["parts"]]


# ---------------------------------------------------------------- today's story, the same figures
W = json.loads(Path("tests/fixtures/wall-node1.json").read_text())
D = json.loads(subprocess.run(["node", "-e", """
const fs = require('fs'), M = require('./app/static/doors-wallmap.js');
const W = JSON.parse(fs.readFileSync('tests/fixtures/wall-node1.json', 'utf8'));
const cap = JSON.parse(fs.readFileSync('app/issues/fixtures/node1-2026-10-06-figures.json', 'utf8')).issues.issues;
const rd = (metric, value, unit, provenance = 'model') => ({ metric, value, unit, provenance });
const I = {}; for (const [k, it] of Object.entries(cap)) I[k] = { ...it, line: (it.line || {}).value ?? null };
I.heat = { ...I.heat, line: null, readouts: [rd('lst', 34.2, '°C'), rd('lst_delta', 4.2, '°C'), rd('lst_night', 27.1, '°C')] };
I.water = { readouts: [rd('rain_24h_mm', 3.4, 'mm'), rd('terrain_upslope_ha', 1.8, 'ha')] };
const story = M.wallStory(W, { issues: I }, { vector: true });
const raw = { ...cap, heat: { ...cap.heat, readouts: I.heat.readouts }, water: I.water };
console.log(JSON.stringify({ issues: raw, chapters: story.flatMap(s => s.chapters.map(c => ({ scale: s.k, k: c.k, n: c.n }))) }));
"""], capture_output=True, text=True, check=True).stdout)
ISSUES = [{"key": k, **v} for k, v in D["issues"].items()]
out = scenes.scenes(W, [], ISSUES, NOW, "home")
shaped(out)
got = by_k(out)
NAMES = {("base", "air"): "dust", ("base", "heat"): "ground", ("community", "air"): "around",
         ("city", "city-air"): "island"}
assert len(D["chapters"]) == 13, len(D["chapters"])
for c in D["chapters"]:
    k = NAMES.get((c["scale"], c["k"]), c["k"])
    assert k in got, ("today's chapter has no scene", c)
    assert [got[k]["figure"]["value"], got[k]["figure"]["unit"]] == c["n"], (k, got[k]["figure"], c["n"])
assert [s["k"] for s in out][:2] == ["sheets", "feels"], [s["k"] for s in out]
assert got["feels"]["figure"]["value"] == round(D["issues"]["heat"]["stack"]["room"]["value"], 1)
print("  - today's chapters are all scenes, with the same figures")

for k in ("ground", "rain", "lab", "rivers", "basin", "grid"):
    assert got[k]["data"]["shape"] == "parts", (k, got[k]["data"])
assert figures(got["ground"]) == [(34.2, "°C"), (4.2, "°C"), (27.1, "°C")], got["ground"]["data"]
assert figures(got["rain"])[:3] == [(3.4, "mm"), (1.8, "ha"), (W["river"]["nearest_km"], "km")], got["rain"]["data"]
assert figures(got["lab"]) == [(W["lab"]["km"], "km")] and got["lab"]["data"]["parts"][0]["label"]["en"] == W["lab"]["name"]
assert figures(got["rivers"]) == [(W["river"]["nearest_km"], "km"), (W["river"]["nearest_m3s"], "m³/s"),
                                  (W["river"]["largest_km"], "km"), (W["river"]["largest_m3s"], "m³/s")]
assert (W["basin"]["properties"]["sub_area"], "km²") in figures(got["basin"]), got["basin"]["data"]
assert got["grid"]["data"]["parts"][0]["figure"] == {"value": W["grid"]["fossil_low_pct"], "unit": "%"}
assert got["around"]["data"]["shape"] == "dots" and len(got["around"]["data"]["dots"]) == len(W["stations"])
assert got["island"]["data"]["shape"] == "dots" and sum(d["ringed"] for d in got["island"]["data"]["dots"]) == 1
smoky = by_k(scenes.scenes({**W, "smoke": {"sector": 1, "from": 3, "to": 6}}, [], ISSUES, NOW, "home"))["smoke"]
assert smoky["data"]["shape"] == "rose" and smoky["data"]["sector"] == 1, smoky["data"]
text = json.dumps([s["data"] for s in out])
assert not re.search(r'"(lat|lon|sensors|sensor_id)"', text), "a scene's drawing names a sensor or a point"
print("  - each scene with figures carries what its drawing needs, and no sensor or point")

# ---------------------------------------------------------------- a pack added is one more scene and one more sheet
LONG = "An invented measure with a name of sixty letters, or so, yes"
assert len(LONG) == 60, len(LONG)
NEW = {"state": "ok", "pack": "zz-new", "name": {"en": LONG, "id": LONG, "es": LONG}, "kind": "context",
       "metric": "zz_count", "unit": "things", "dp": 0, "line": None, "title": None, "readouts": [],
       "provenance": "partial", "stack": {"room": None, "yard": {"value": 7, "n": 1, "provenance": "partial"},
                                          "ring": None, "region": None},
       "time": {"at": NOW.isoformat(), "grain": "hour", "beat": "PT1H", "status": "on_time"}}


def sheets_of(issues):
    body = {"issues": {i["key"]: {k: v for k, v in i.items() if k != "key"} for i in issues}}
    return layers.build([], body, [], NOW, "home")["layers"]


before = scenes.scenes(W, sheets_of(ISSUES), ISSUES, NOW, "home")
after = scenes.scenes(W, sheets_of(ISSUES + [{"key": "zz", **NEW}]), ISSUES + [{"key": "zz", **NEW}], NOW, "home")
shaped(after)
assert len(after) == len(before) + 1, ([s["k"] for s in before], [s["k"] for s in after])
assert len(after[0]["layers"]) == len(before[0]["layers"]) + 1 == after[0]["figure"]["value"]
new = by_k(after)["issue-zz"]
assert new["figure"] == {"value": 7, "unit": "things"} and LONG in new["says"]["en"] and new["title"]["en"] == LONG, new
assert figures(new) == [(7, "things")] and new["data"]["parts"][0]["label"]["en"] == "the street", new["data"]
assert [x["key"] for x in new["layers"]] == ["zz"], new["layers"]
section = {"section": True, "id": "zz-counts", "pack": "zz-new", "wall": True, "title": NEW["name"], "readouts": [
    {"metric": "zz_count", "value": 12, "unit": "things", "dp": 0, "status": "on_time", "at": NOW.isoformat(),
     "label": {"en": "things counted", "id": "benda dihitung", "es": "cosas contadas"}}]}
with_section = scenes.scenes(W, [], ISSUES + [section], NOW, "home")
assert by_k(with_section)["section-zz-counts"]["figure"] == {"value": 12, "unit": "things"}
assert figures(by_k(with_section)["section-zz-counts"]) == [(12, "things")]
assert "section-zz-counts" not in by_k(scenes.scenes(W, [], ISSUES + [{**section, "wall": False}], NOW, "home"))
print("  - a new pack is one more scene and one more sheet, long name and no line included")

# ---------------------------------------------------------------- a scene says a thing once, and says what it is
says_of = lambda out, k: by_k(out)[k]["says"]["en"]  # noqa: E731
quiet = [{**W["stations"][0], "pm25": [None]}] * 3
some = scenes.scenes({**W, "stations": W["stations"] + quiet}, [], ISSUES, NOW, "home")
dots_ = len(by_k(some)["around"]["data"]["dots"])
assert dots_ == len(W["stations"]) and f"one of the {dots_} stations" in says_of(some, "around"), says_of(some, "around")
assert "Another 3 sent no figure." in says_of(some, "around"), says_of(some, "around")
assert "Another" not in says_of(out, "around"), says_of(out, "around")
# the dots are the stations and the source counts the sensors, so the source says what they are for
src_ = by_k(out)["around"]["src"]
assert re.fullmatch(r"the figure is from \d+ sensors", src_["en"]), src_
assert re.fullmatch(r"angkanya dari \d+ sensor", src_["id"]) and re.fullmatch(r"la cifra es de \d+ sensores", src_["es"]), src_
none_in = {**W["island"], "items": W["island"]["items"] + [{"place": "zz", "pm25": None}]}
isle = scenes.scenes({**W, "island": none_in}, [], ISSUES, NOW, "home")
n_isle = len(by_k(isle)["island"]["data"]["dots"])
assert says_of(isle, "island").startswith(f"{n_isle} stations across"), says_of(isle, "island")

large = next(x for x in W["grid"]["plants"] if x.get("large"))
twice = scenes.scenes({**W, "grid": {**W["grid"], "plants": [large, {**large}]}}, [], ISSUES, NOW, "home")
labels = [x["label"]["en"] for x in by_k(twice)["grid"]["data"]["parts"]]
assert len(labels) == len(set(labels)), labels

head = {**W["basin"], "properties": {**W["basin"]["properties"], "sub_area": 12.5, "up_area": 12.5}}
top = scenes.scenes({**W, "basin": head}, [], ISSUES, NOW, "home")
assert figures(by_k(top)["basin"]).count((12.5, "km²")) == 1, figures(by_k(top)["basin"])

lst = next(r for i in ISSUES if i["key"] == "heat" for r in i["readouts"] if r["metric"] == "lst")
again = {**section, "id": "zz-ground", "readouts": [{**lst, "status": "on_time"}]}
assert "section-zz-ground" not in by_k(scenes.scenes(W, [], ISSUES + [again], NOW, "home"))
other = {**again, "readouts": [{**lst, "status": "on_time", "value": lst["value"] + 3}]}
assert "section-zz-ground" in by_k(scenes.scenes(W, [], ISSUES + [other], NOW, "home"))

RD = {"metric": "zz_gust", "value": 6.5, "unit": "m/s", "dp": 1, "status": "on_time", "at": NOW.isoformat(),
      "label": {"en": "gusts", "id": "embusan", "es": "ráfagas"}}
both = [{"key": "zz", **NEW, "stack": dict.fromkeys(NEW["stack"]), "readouts": [RD]}, {**section, "readouts": [RD]}]
own = by_k(scenes.scenes(W, [], ISSUES + both, NOW, "home"))
assert "issue-zz" in own and "section-zz-counts" not in own, sorted(own)
# only the reading a drawn scene tells is left out: the section's others stay, and so does another source's equal figure
RD2 = {**RD, "metric": "zz_calm", "value": 2, "unit": "h", "dp": 0}
kept = by_k(scenes.scenes(W, [], ISSUES + [both[0], {**section, "readouts": [RD, RD2]}], NOW, "home"))
assert figures(kept["section-zz-counts"]) == [(2, "h")] and kept["section-zz-counts"]["figure"]["value"] == 2, kept
for apart in ({"source": "another"}, {"unit": "km/h"}):
    own = by_k(scenes.scenes(W, [], ISSUES + [both[0], {**section, "readouts": [{**RD, **apart}]}], NOW, "home"))
    assert "section-zz-counts" in own, (apart, sorted(own))
# a reading looked at for a scene that is not drawn has been told by nobody
WAVE = {"metric": "wave_period_s", "value": 9.5, "unit": "s", "dp": 1, "status": "on_time", "at": NOW.isoformat(),
        "label": {"en": "period", "id": "periode", "es": "periodo"}}
wall_ = scenes._Wall(W, [], [{"key": "zz", **NEW, "readouts": [WAVE]}], NOW)
assert wall_.readout("zz", "wave_period_s") and not wall_.told, wall_.told

NOTE = {"en": "Things counted from above, once a day. A small one is not seen.", "id": "Benda dihitung dari atas. Lagi.",
        "es": "Cosas contadas desde arriba. Otra."}
told = by_k(scenes.scenes(W, [], ISSUES + [{**section, "note": NOTE}], NOW, "home"))["section-zz-counts"]
assert told["says"]["en"] == "Things counted from above, once a day.", told["says"]
assert told["says"]["es"] == "Cosas contadas desde arriba.", told["says"]
assert not any(told["src"].values()), ("the source repeats the title", told["src"])
named = {"key": "zz", **NEW, "name": {"en": "Things", "id": "Benda", "es": "Cosas"}, "about": NOTE}
plain = by_k(scenes.scenes(W, [], ISSUES + [named], NOW, "home"))["issue-zz"]
assert plain["says"]["en"] == "Things counted from above, once a day." and not any(plain["src"].values()), plain
titled = by_k(scenes.scenes(W, [], ISSUES + [{**named, "title": {loc: "More than usual." for loc in ("en", "id", "es")}}],
                            NOW, "home"))["issue-zz"]
assert titled["says"]["en"] == "More than usual. Things counted from above, once a day.", titled["says"]
long_note = {loc: "word " * 60 + "end." for loc in ("en", "id", "es")}
assert by_k(scenes.scenes(W, [], ISSUES + [{**named, "about": long_note}], NOW, "home"))["issue-zz"]["says"]["en"] == "Things."
print("  - a figure, a plant or a pack's reading is told once, and a pack's scene says what it counts")

# ---------------------------------------------------------------- a community node never says house
os.environ["NODE_KIND"] = "community"
com = scenes.scenes({**W, "house": False}, sheets_of(ISSUES), ISSUES, NOW, "community")
os.environ.pop("NODE_KIND")
assert len(com) == len(before), [s["k"] for s in com]
for s in com:
    labels = [p["label"] for key in ("places", "parts") for p in (s["data"] or {}).get(key) or []]
    for field in [s["title"], s["says"], s["src"], *labels]:
        for loc, text in field.items():
            assert not HOUSE.search(text), (s["k"], loc, text)
assert any(HOUSE.search(s["says"]["en"]) for s in before), "a house node does say house"
print("  - on a community node no sentence says house, in three languages")

# ---------------------------------------------------------------- everything stale: the sheets and their days
old = copy.deepcopy(ISSUES)
for i in old:
    i["time"] = {"at": "2026-01-02T03:00:00+00:00", "status": "history"}
sheets = [{"key": "zz", "figure": {"value": 3, "unit": "u"}, "state": "partial",
           "time": {"at": "2026-01-02T03:00:00+00:00", "status": "history", "word": {"en": "2 Jan"}}}]
left = scenes.scenes(W, sheets, old, NOW, "home")
assert [s["k"] for s in left] == ["sheets"], [s["k"] for s in left]
assert left[0]["layers"] == [{"key": "zz", "figure": {"value": 3, "unit": "u"}, "state": "partial",
                              "at": "2026-01-02T03:00:00+00:00", "when": {"en": "2 Jan"}}], left[0]["layers"]
print("  - with everything stale one scene is left, the sheets with their days")

# ---------------------------------------------------------------- the route, on a database
con = psycopg.connect(url, row_factory=dict_row)
cur = con.cursor()
main.db = wall.db = lambda: nullcontext(con)           # the route reads inside this transaction
import packs  # noqa: E402
cur.execute(packs.module("place").DDL)
home = h3.latlng_to_cell(LAT, LON, 8)
clat, clon = h3.cell_to_latlng(home)
cur.execute("DELETE FROM place_features")
cur.execute("DELETE FROM place_runs")
cur.execute("INSERT INTO place_runs (run_at, radius_m, n_features, source, lat, lon) VALUES (now(), 1800, 2, 'test', %s, %s)",
            (clat, clon))


def square(osm_id, kind, at, d):
    la, lo = at
    ring = [[lo - d, la - d], [lo + d, la - d], [lo + d, la + d], [lo - d, la + d], [lo - d, la - d]]
    cur.execute("INSERT INTO place_features (osm_id, osm_type, kind, tags, geom) VALUES (%s, 'way', %s, '{}', "
                "ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))",
                (osm_id, kind, json.dumps({"type": "Polygon", "coordinates": [ring]})))


patches = sorted(h3.cell_to_children(home, 9))
square(9001, "building", h3.cell_to_latlng(patches[0]), 0.0004)
square(9002, "green", h3.cell_to_latlng(patches[1]), 0.0004)

INDOOR, YARD = "zz-indoor-probe-9931", "zz-yard-probe-9932"
for sid, name, indoor in ((INDOOR, "zzatticroom", True), (YARD, "zzgatepost", False)):
    cur.execute("INSERT INTO sensors (sensor_id, source, name, lat, lon, kind, indoor, local, cadence) "
                "VALUES (%s, 'zz-src', %s, %s, %s, 'sensor', %s, true, 'PT1H')", (sid, name, LAT, LON, indoor))
for sid, temp, rh, dust in ((INDOOR, 38.3, 71, 77.7), (YARD, 31.2, 60, 11.1)):
    for metric, value in (("temp", temp), ("humidity", rh), ("pm25", dust)):
        cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) "
                    "SELECT now() - make_interval(hours => h, mins => 1), %s, %s, %s FROM generate_series(0, 190) h",
                    (sid, metric, value))
IN_FELT, OUT_FELT = f"{engine.apparent(38.3, 71):.1f}", f"{engine.apparent(31.2, 60):.1f}"   # over the line, both


def answer(trusted, fresh=True):
    main._INDOOR["at"] = 0.0
    if fresh:
        wall.forget()
    a = wall.wall(SimpleNamespace(state=SimpleNamespace(share_trusted=trusted), headers={},
                                  client=SimpleNamespace(host="203.0.113.9")))
    assert set(a) == {"home", "centre", "scales", "house", "own", "hours", "stations", "island", "roofs", "lab",
                      "rivers", "basin", "river", "grid", "change", "smoke", "scenes"}, sorted(a)
    shaped(a["scenes"])
    return a["scenes"]


def hours_with(sensor):
    """How many of the last 24 hours, the running one with them, hold a reading of this sensor: they come hourly, so
    only the running hour can lack one. Counted from the readings and this
    transaction's own clock, the one the rows were written by, not from what the node says."""
    cur.execute("SELECT date_trunc('hour', max(ts)) = date_trunc('hour', now()) FROM readings WHERE sensor_id = %s",
                (sensor,))
    row = cur.fetchone()
    return 24 if (row[0] if isinstance(row, tuple) else next(iter(row.values()))) else 23


mine = by_k(answer(True))
for k in ("sheets", "feels", "day", "kilometre", "tomorrow", "line", "dust"):
    assert k in mine, (k, list(mine))
assert list(mine)[:7] == ["sheets", "feels", "day", "kilometre", "tomorrow", "line", "dust"], list(mine)
assert mine["feels"]["figure"] == {"value": float(IN_FELT), "unit": "°C"} and mine["dust"]["figure"]["value"] == 77.7
assert re.search(r"under 35° for 0 of the last (\d+) hours, the street went past it for \1\.",
                 mine["day"]["says"]["en"]), mine["day"]["says"]["en"]
assert mine["tomorrow"]["word"] == "model" and mine["tomorrow"]["figure"] == {"value": 24, "unit": "h"}, mine["tomorrow"]
# Now says tomorrow by the forecast, so the Wall says what this one goes by
for loc, by in (("en", "If tomorrow goes like this week, "), ("id", "Kalau besok seperti minggu ini, "),
                ("es", "Si mañana es como esta semana, ")):
    assert mine["tomorrow"]["says"][loc].startswith(by), mine["tomorrow"]["says"]
assert mine["kilometre"]["figure"]["value"] == 1, mine["kilometre"]
assert "1 of" in mine["kilometre"]["says"]["en"] and "in 1." in mine["kilometre"]["says"]["en"], mine["kilometre"]
print("  - the route: the first seven scenes in order, from the node's own readings")


def told(scenes):
    """What an answer says, with its times taken out: the seconds of a time can read like a temperature."""
    return re.sub(r"\d{4}-\d\d-\d\dT[0-9:.+-]+", "<time>", json.dumps(scenes, ensure_ascii=False))


def places(s):
    return {p["key"]: p for p in s["data"]["places"]}


day, week, ahead, dust = (mine[k]["data"] for k in ("day", "line", "tomorrow", "dust"))
assert (day["shape"], week["shape"], ahead["shape"], dust["shape"]) == ("hours", "week", "rings", "fill")
assert list(places(mine["day"])) == ["room", "yard"] and day["line"] == 35
# the newest reading is a minute old, so in the first minute of an hour the running hour has none and 23 are left
n = len(day["hours"])
assert n == hours_with(YARD) and f"of the last {n} hours" in mine["day"]["says"]["en"], (day["hours"], mine["day"]["says"]["en"])
assert all(0 <= h <= 23 for h in day["hours"])
for p in places(mine["day"]).values():
    assert len(p["values"]) == n and any(v is not None for v in p["values"]), p["values"]
assert {round(v, 1) for v in places(mine["day"])["room"]["values"] if v is not None} == {float(IN_FELT)}
for p in places(mine["line"]).values():
    assert len(p["over"]) == 168 and set(p["over"]) <= {True, False, None}
    assert p["n"] == sum(v is True for v in p["over"]) and p["of"] == sum(v is not None for v in p["over"])
assert mine["line"]["figure"]["value"] == places(mine["line"])["room"]["n"] >= 160, mine["line"]["figure"]
for p in places(mine["tomorrow"]).values():
    assert len(p["values"]) == 24 and all(v is None or v > 35 for v in p["values"])
assert ahead["date"] == (datetime.now(timezone.utc) + timedelta(days=1)).date().isoformat()
assert {k: p["value"] for k, p in places(mine["dust"]).items()} == {"room": 77.7, "yard": 11.1}, dust
assert dust["line"] == 15, dust
print("  - the day, the week, tomorrow and the dust come with the hours and places the page draws")

for kind in ("", "community"):
    os.environ["NODE_KIND"] = kind
    theirs = answer(False)
    text = told(theirs)
    for secret in (IN_FELT, "38.3", "77.7", INDOOR, "zzatticroom", "zzgatepost", YARD, home, "-33.0", "-140.0"):
        assert secret not in text, (kind, secret, text[max(0, text.find(secret) - 200):text.find(secret) + 80])
    assert not re.search(r"\b8[0-9a-f]{14}\b", text), "a cell id"
    assert by_k(theirs)["feels"]["figure"]["value"] == float(OUT_FELT), by_k(theirs)["feels"]
    for k in ("day", "tomorrow", "line"):               # worked out with no indoor series at all
        assert not re.search(r"\bhouse\b", by_k(theirs)[k]["says"]["en"]), (kind, k, by_k(theirs)[k]["says"]["en"])
        assert [p["key"] for p in by_k(theirs)[k]["data"]["places"]] == ["yard"], (kind, k)
os.environ.pop("NODE_KIND")
print("  - a stranger's scenes hold no indoor figure, name or cell, on a house and on a community node")

answer(True)
after = told(answer(False, fresh=False))
for secret in (IN_FELT, "77.7", INDOOR, "zzatticroom"):
    assert secret not in after, ("the household's kept copy reaches a visitor", secret)
assert "77.7" in told(answer(True, fresh=False)), "and the household still has its own"
print("  - a visitor who asks right after the household gets their own copy")

# a second, open station beside the gate, cool all week; then the gate's thermometer is made private
cur.execute("INSERT INTO sensors (sensor_id, source, name, lat, lon, kind, indoor, local, cadence) "
            "VALUES ('zz-open-probe', 'zz-open', 'zzwell', %s, %s, 'sensor', false, true, 'PT1H')", (LAT, LON))
for metric, value in (("temp", 21.0), ("humidity", 60)):
    cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) "
                "SELECT now() - make_interval(hours => h, mins => 1), 'zz-open-probe', %s, %s "
                "FROM generate_series(0, 190) h", (metric, value))
cur.execute("INSERT INTO channel_roles (source, metric, role, declared_by) VALUES ('zz-src', 'temp', 'private', 'test')")
# hot enough that the middle of the two thermometers is over the line wherever the private one is counted
cur.execute("UPDATE readings SET value = 55 WHERE sensor_id = %s AND metric = 'temp'", (YARD,))
# every reading written as the clock said OUT_FELT seconds: a time is not a figure, and the look below knows it
cur.execute("UPDATE readings SET ts = date_trunc('minute', ts) + make_interval(secs => %s)", (float(OUT_FELT),))
theirs = by_k(answer(False))
open_hours = hours_with("zz-open-probe")
open_felt = f"{engine.apparent(21.0, 60):.1f}"
assert theirs["feels"]["figure"]["value"] == float(open_felt), ("a private channel reaches a stranger", theirs["feels"])
assert theirs["day"]["figure"]["value"] == open_hours and theirs["line"]["figure"]["value"] == 0, (open_hours, theirs["day"], theirs["line"])
assert re.search(r"this week, [a-z ]+ stays? under \d+°\.$", theirs["tomorrow"]["says"]["en"]), ("a private week reaches a stranger", theirs["tomorrow"])
text = told(list(theirs.values()))
for secret in (OUT_FELT, "zzwell", "zz-open"):
    assert secret not in text, ("a private figure or a station's name", secret, text[max(0, text.find(secret) - 200):text.find(secret) + 80])
print("  - a private channel adds nothing to a stranger's scenes")

cur.execute("DELETE FROM readings")
cur.execute("DELETE FROM readings_1h_done")
cur.execute("DELETE FROM channel_roles WHERE source = 'zz-src'")
for metric in ("temp", "humidity", "pm25"):
    cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (now() - interval '40 days', %s, %s, 30)",
                (YARD, metric))
assert [s["k"] for s in answer(True)] == ["sheets"], [s["k"] for s in answer(True)]
print("  - a node that has heard nothing for weeks sends the sheets alone")
con.rollback()
con.close()
