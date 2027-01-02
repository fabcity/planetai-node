"""What the numbers say: seven sentences the node works out from its own record, and the ones a pack adds.

  · each of the seven, worked by hand from round numbers, and worked out again from what its picture is given
  · with one fact fewer than it needs, it is left out
  · an hour nobody heard is null and is counted nowhere
  · a community node's sentences speak of no house and of nothing a household did, and hold nothing read inside one
  · a pack's wrong insight is left out alone, with its reason said once
  · nothing here can write

Run: PYTHONPATH=app python3 tests/test_insights.py
"""
import atexit
import copy
import json
import os
import re
import shutil
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))
os.environ.setdefault("PACKS_DIR", str(ROOT / "packs"))
os.environ["DATABASE_URL"] = "postgresql://x:x@127.0.0.1:1/x"

import settings              # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {}}
import insights as N         # noqa: E402

TZ = "Asia/Makassar"
ZONE = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 25, 8, 30, tzinfo=ZONE)
START = datetime(2026, 12, 18, 9, tzinfo=ZONE)            # 168 hours, the last one is 08:00 today
AT = [START + timedelta(hours=i) for i in range(168)]
LANGS = {"en", "id", "es"}


def week(f):
    return [f(t) for t in AT]


# Dust: 20 at 19:00 to 21:00 on three evenings (9 hours) and at 12:00 on five days (5 hours), 15 in every other hour.
# 15 is the line itself, which is not past it.
EVENINGS = {(19, h) for h in (19, 20, 21)} | {(20, h) for h in (19, 20, 21)} | {(21, h) for h in (19, 20, 21)}
NOONS = {(d, 12) for d in (19, 20, 21, 22, 23)}
FACTS = {
    "start": START,
    "line": 15.0,
    "dust": week(lambda t: 20.0 if (t.day, t.hour) in EVENINGS | NOONS else 15.0),
    # the street is 30 in the afternoon and 25 otherwise, 34 once; the house is 28 in the afternoon and 26 otherwise
    "street": week(lambda t: 34.0 if (t.day, t.hour) == (22, 14) else 30.0 if 12 <= t.hour < 17 else 25.0),
    "house": week(lambda t: 29.0 if (t.day, t.hour) == (22, 14) else 28.0 if 12 <= t.hour < 17 else 26.0),
    "asks": {"asked": 12, "answered": 9},
    "windows": {"acts": 5, "quiet": 4},
    "roofs": {"seen": 240, "missing": 31, "at": datetime(2026, 12, 3, 4, tzinfo=timezone.utc), "beat": "P30D"},
    "day": {"dust": [10.0] * 19 + [33.0, 22.0] + [10.0] * 3, "days": 40,
            "first": datetime(2026, 11, 15, 9, tzinfo=ZONE), "last": datetime(2026, 12, 25, 8, tzinfo=ZONE)},
    "packs": [],
}
SEVEN = ["over-the-line", "street-against-house", "cooler-inside", "asks-answered", "windows-worked",
         "roofs-missing", "dust-by-hour"]


def with_(**change):
    f = copy.deepcopy(FACTS)
    for k, v in change.items():
        if isinstance(v, dict) and isinstance(f.get(k), dict):
            f[k].update(v)
        else:
            f[k] = v
    return f


def said(f, key, kind="home"):
    return next((x for x in N.build(f, kind, NOW, TZ) if x["key"] == key), None)


ALL = N.build(FACTS, "home", NOW, TZ)
assert [x["key"] for x in ALL] == SEVEN, [x["key"] for x in ALL]
by = {x["key"]: x for x in ALL}
for x in ALL:
    assert set(x) == {"key", "pack", "at", "figure", "says", "from", "opens", "draw"}, (x["key"], sorted(x))
    assert x["pack"] is None and x["at"] == "ahead"
    assert set(x["says"]) == LANGS and all(s.strip() for s in x["says"].values()), x["says"]
    assert set(x["from"]) == {"since", "to", "status", "word"} and set(x["from"]["word"]) == LANGS, x["from"]
    assert set(x["opens"]) == {"door", "at"} and x["opens"]["door"] in "now place map node data wall".split()
    assert set(x["figure"]) - {"of"} == {"value", "unit", "dp", "model"}, x["figure"]
    assert set(x["draw"]) == {"shape", "line", "start", "series"}, x["draw"]
json.dumps(ALL)                                            # nothing in it that cannot be sent
assert [x["draw"]["shape"] for x in ALL] == ["over", "lag", "cool", "acts", "air", "roofs", "dust"]

# ── the figures, by hand ────────────────────────────────────────────────────────
o = by["over-the-line"]
assert o["figure"] == {"value": 14, "unit": "h", "dp": 0, "model": False}, o["figure"]
assert o["says"] == {"en": "Dust passed the line for 14 hours this week, 9 of them at night.",
                     "id": "Debu melewati batas selama 14 jam minggu ini, 9 di antaranya pada malam hari.",
                     "es": "El polvo pasó la línea durante 14 horas esta semana, 9 de ellas de noche."}, o["says"]
assert o["from"] == {"since": "2026-12-18", "to": "2026-12-25", "status": "on_time",
                     "word": {"en": "this week", "id": "minggu ini", "es": "esta semana"}}, o["from"]
assert o["opens"] == {"door": "data", "at": "week/air"} and o["draw"]["line"] == 15.0
assert o["draw"]["start"] == "2026-12-18T09:00:00+08:00", o["draw"]["start"]

s = by["street-against-house"]
assert s["figure"] == {"value": 34.0, "unit": "°C", "dp": 1, "model": False}, s["figure"]
assert s["says"]["en"] == ("The street was hottest at 14:00 on 22 December, at 34.0°. "
                           "The house had 29.0° in that hour."), s["says"]
assert "34,0°" in s["says"]["id"] and "29,0°" in s["says"]["id"] and "22 Desember" in s["says"]["id"], s["says"]
assert "34.0°" in s["says"]["es"] and "22 de diciembre" in s["says"]["es"], s["says"]

# seven afternoons of five hours (19 to 24 December, and the 18th): 34 hours of 2 degrees and one of 5
c = by["cooler-inside"]
assert c["figure"] == {"value": 2.1, "unit": "°C", "dp": 1, "model": False}, c["figure"]
assert c["says"]["en"] == "The house was 2.1° cooler than the street in the afternoons this week.", c["says"]

a = by["asks-answered"]
assert a["figure"] == {"value": 9, "of": 12, "unit": "", "dp": 0, "model": False}, a["figure"]
assert a["says"]["en"] == "9 of 12 asks were answered in the house within a day.", a["says"]
assert a["from"]["since"] == "2026-11-25" and a["from"]["word"]["en"] == "the last 30 days", a["from"]

w = by["windows-worked"]
assert w["figure"] == {"value": 4, "of": 5, "unit": "", "dp": 0, "model": False}, w["figure"]
assert w["says"]["en"] == "After opening the windows, the alert stayed quiet for two days 4 times out of 5.", w["says"]
assert w["from"]["since"] == "2025-12-25" and w["from"]["word"]["en"] == "the last 12 months", w["from"]

r = by["roofs-missing"]
assert r["figure"] == {"value": 31, "of": 240, "unit": "", "dp": 0, "model": True}, r["figure"]
assert r["says"]["en"] == "The satellite sees 240 roofs around here, and 31 of them are not on the map.", r["says"]
assert r["from"]["to"] == "2026-12-03" and r["from"]["status"] == "on_time", r["from"]
assert r["opens"]["door"] == "place"

d = by["dust-by-hour"]
assert d["figure"] == {"value": 19, "unit": ":00", "dp": 0, "model": False}, d["figure"]
assert d["says"]["en"] == "Over 40 days, the dustiest hour is 19:00, with 33 µg/m³ on average.", d["says"]
assert d["from"]["since"] == "2026-11-15" and d["from"]["to"] == "2026-12-25", d["from"]
print("  the seven, by hand                                  ok")

# ── the picture holds the numbers the sentence was made from ────────────────────


def night(i):
    return AT[i].hour >= 18 or AT[i].hour < 6


ser = {x["key"]: x["draw"]["series"] for x in ALL}
past = [i for i, v in enumerate(ser["over-the-line"]["dust"]) if v is not None and v > o["draw"]["line"]]
assert len(ser["over-the-line"]["dust"]) == 168 and len(past) == 14 and sum(map(night, past)) == 9
both = [(x, y) for x, y in zip(ser["street-against-house"]["street"], ser["street-against-house"]["house"]) if None not in (x, y)]
assert max(both)[0] == s["figure"]["value"] and max(both)[1] == 29.0
both = [(x, y) for x, y in zip(ser["cooler-inside"]["street"], ser["cooler-inside"]["house"]) if None not in (x, y)]
assert len(both) == 35 and round(sum(x - y for x, y in both) / 35, 1) == c["figure"]["value"]
assert ser["asks-answered"] == {"asked": [12], "answered": [9]}
assert ser["windows-worked"] == {"acts": [5], "quiet": [4]}
assert ser["roofs-missing"] == {"satellite": [240], "map": [209]} and 240 - 209 == r["figure"]["value"]
assert ser["dust-by-hour"]["dust"].index(max(ser["dust-by-hour"]["dust"])) == d["figure"]["value"]
print("  the figure again, from its picture                  ok")

# ── too little to say ───────────────────────────────────────────────────────────


def heard(values, n):
    """The same week with only its first n hours heard."""
    return [v if i < n else None for i, v in enumerate(values)]


def only(values, days):
    return [v if t.day in days else None for v, t in zip(values, AT)]


assert said(with_(dust=heard(FACTS["dust"], 100)), "over-the-line")
assert not said(with_(dust=heard(FACTS["dust"], 99)), "over-the-line"), "99 hours is too little to say"
assert said(with_(house=only(FACTS["house"], {20, 21, 22})), "street-against-house")
assert not said(with_(house=only(FACTS["house"], {21, 22})), "street-against-house")
assert not said(with_(street=only(FACTS["street"], {18, 19, 20}), house=only(FACTS["house"], {21, 22, 23})),
                "street-against-house"), "each heard three days, and never in the same hour"
noon = [v if t.hour == 13 and t.day in (20, 21, 22) else None for v, t in zip(FACTS["house"], AT)]
assert said(with_(house=noon), "cooler-inside")["figure"]["value"] == 2.0
assert not said(with_(house=[v if t.day != 20 else None for v, t in zip(noon, AT)]), "cooler-inside")
early = [v if not 12 <= t.hour < 17 else None for v, t in zip(FACTS["house"], AT)]
assert not said(with_(house=early), "cooler-inside"), "17:00 and 11:00 are not the afternoon"
assert said(with_(asks={"asked": 3, "answered": 0}), "asks-answered")["figure"]["value"] == 0
assert not said(with_(asks={"asked": 2, "answered": 2}), "asks-answered")
assert said(with_(windows={"acts": 3, "quiet": 3}), "windows-worked")
assert not said(with_(windows={"acts": 2, "quiet": 2}), "windows-worked")
for gone in ({"seen": None}, {"missing": None}, {"seen": 0, "missing": 0}):
    assert not said(with_(roofs=gone), "roofs-missing"), gone
assert said(with_(day={"days": 14}), "dust-by-hour") and not said(with_(day={"days": 13}), "dust-by-hour")
for k in ("dust", "street", "house", "asks", "windows", "roofs", "day", "line"):
    f = with_()
    f[k] = None
    N.build(f, "home", NOW, TZ)                            # one missing fact stops nothing else
    del f[k]
    assert N.build(f, "home", NOW, TZ)
assert N.build({}, "home", NOW, TZ) == []
print("  one fact fewer, and it is not said                  ok")

# ── an hour nobody heard ────────────────────────────────────────────────────────
gap = list(FACTS["dust"])
gap[AT.index(datetime(2026, 12, 19, 19, tzinfo=ZONE))] = None
g = said(with_(dust=gap), "over-the-line")
assert g["figure"]["value"] == 13 and g["draw"]["series"]["dust"].count(None) == 1, "null, and counted nowhere"
assert "13 hours this week, 8 of them" in g["says"]["en"], g["says"]
quiet = said(with_(dust=heard(FACTS["dust"], 120)), "over-the-line")
assert quiet["from"]["status"] == "history", ("the last hour heard was two days ago", quiet["from"])
late = said(with_(dust=heard(FACTS["dust"], 166)), "over-the-line")
assert late["from"]["status"] == "on_time", ("two hours behind is still on time for an hourly reading", late["from"])

# ── the words, when a number is one or none ─────────────────────────────────────
flat = [15.0] * 168
assert said(with_(dust=flat), "over-the-line")["says"]["en"] == "Dust never passed the line in the 168 hours heard this week."
one = list(flat)
one[AT.index(datetime(2026, 12, 20, 12, tzinfo=ZONE))] = 16.0
assert said(with_(dust=one), "over-the-line")["says"]["en"] == "Dust passed the line for 1 hour this week, by day."
one[AT.index(datetime(2026, 12, 20, 12, tzinfo=ZONE))] = 15.0
one[AT.index(datetime(2026, 12, 20, 5, tzinfo=ZONE))] = 16.0
assert said(with_(dust=one), "over-the-line")["says"]["en"] == "Dust passed the line for 1 hour this week, at night."
one[AT.index(datetime(2026, 12, 20, 18, tzinfo=ZONE))] = 16.0
assert "2 hours this week, all of them at night" in said(with_(dust=one), "over-the-line")["says"]["en"]
warm = said(with_(house=[33.0] * 168), "cooler-inside")
assert warm["figure"]["value"] == -2.9 and "2.9° warmer than the street" in warm["says"]["en"], warm
same = said(with_(house=list(FACTS["street"])), "cooler-inside")
assert same["figure"]["value"] == 0 and "as warm as the street" in same["says"]["en"], same
assert str(same["figure"]["value"]) != "-0.0"
assert "all of them are on the map" in said(with_(roofs={"missing": 0}), "roofs-missing")["says"]["en"]
assert "1 of them is not on the map" in said(with_(roofs={"missing": 1}), "roofs-missing")["says"]["en"]
print("  gaps, ones and nones                                ok")

# ── a community node ────────────────────────────────────────────────────────────
town = N.build(FACTS, "community", NOW, TZ)
HOUSEHOLD = ("street-against-house", "cooler-inside", "asks-answered", "windows-worked")
assert [x["key"] for x in town] == [k for k in SEVEN if k not in HOUSEHOLD], town
for x in town:
    for text in [*x["says"].values(), *x["from"]["word"].values()]:
        assert not re.search(r"\b(house|home|rumah|casa|hogar)", text, re.I), text
told = json.dumps([x["says"] for x in town], ensure_ascii=False)
for words in ("asks were answered", "permintaan dijawab", "peticiones", "opening the windows", "jendela", "ventanas"):
    assert words not in told, (words, "what a household did is told on a community node")
assert "26.0" not in json.dumps(town) and "28.0" not in json.dumps(town), "the hours inside are nowhere in it"

# a stranger's facts hold no house at all (tests/test_insights_pg.py), and then neither do the answers
f = with_()
del f["house"]
out = N.build(f, "home", NOW, TZ)
assert [x["key"] for x in out] == [k for k in SEVEN if k not in ("street-against-house", "cooler-inside")]
assert "street-against" not in json.dumps(out) and "cooler" not in json.dumps(out)
print("  a community node, and a reader without a token      ok")

# ── a pack's own ────────────────────────────────────────────────────────────────
TMP = Path(tempfile.mkdtemp())
atexit.register(shutil.rmtree, TMP, True)
THREE = {"en": "{value} frogs were heard in {n} nights.", "id": "{value} katak terdengar dalam {n} malam.",
         "es": "Se oyeron {value} ranas en {n} noches."}
GOOD = {"key": "frogs", "query": "SELECT 7 AS value, now() AS at, 9 AS n", "at_least": 5,
        "figure": {"unit": "frogs", "dp": 0}, "says": THREE}


def shelf(name, *entries, text=None):
    p = TMP / name
    p.mkdir(exist_ok=True)
    (p / "layers.yml").write_text(text if text is not None else json.dumps({"layers": [], "insights": list(entries)}))
    return {"id": name, "path": str(p)}


warned = []
N.log.warning = lambda msg, *args: warned.append(msg % args)
got = N.load([shelf("pond", GOOD)])
assert [(x["pack"], x["key"], x["at_least"], x["beat"]) for x in got] == [("pond", "frogs", 5, "P1D")] and not warned, (got, warned)
assert N.load([shelf("plain", text="layers: []\n")]) == [] and not warned, "a pack without one is no fault"
assert N.load([{"id": "none", "path": str(TMP / "none")}]) == [] and not warned


def refused(why, **change):
    warned.clear()
    bad = {k: v for k, v in {**copy.deepcopy(GOOD), **change}.items() if v is not ...}
    left = N.load([shelf("wrong", bad, {**GOOD, "key": "toads"})])
    assert [x["key"] for x in left] == ["toads"], (why, "the good one beside it stands", left)
    assert len(warned) == 1 and "wrong" in warned[0], (why, warned)
    N.load([shelf("wrong", bad, {**GOOD, "key": "toads"})])
    assert len(warned) == 1, (why, "said once", warned)
    N._said.clear()


refused("no key", key=...)
refused("a key that is no address", key="Frogs & toads")
refused("one of the node's own", key="over-the-line")
refused("no query", query=...)
refused("two statements", query="SELECT 1 AS value, now() AS at, 1 AS n; DROP TABLE alerts")
refused("a write", query="DELETE FROM alerts")
refused("round the private filter", query="SELECT value, ts AS at, 1 AS n FROM public.readings")
refused("the same, with a comment in it", query="SELECT value, ts AS at, 1 AS n FROM public/**/.readings")
refused("the same, spelled out", query=r'SELECT value, ts AS at, 1 AS n FROM U&"\0070ublic".readings')
refused("a query inside a query", query="SELECT 1 AS value, now() AS at, length(query_to_xml('x', true, true, '')::text) AS n")
refused("round it with quotes", query='SELECT value, ts AS at, 1 AS n FROM "public" . readings')
# What Postgres keeps about each column holds values from it, a sensor's latitude among them.
refused("the catalogue", query="SELECT null_frac AS value, now() AS at, 1 AS n FROM pg_stats WHERE attname = 'lat'")
refused("the catalogue in quotes", query='SELECT null_frac AS value, now() AS at, 1 AS n FROM "pg_stats"')
refused("the other catalogue", query="SELECT count(*) AS value, now() AS at, 1 AS n FROM information_schema.tables")
refused("PostGIS's own schema", query="SELECT count(*) AS value, now() AS at, 1 AS n FROM topology.layer")
refused("a query in a text", query="SELECT ndoc AS value, now() AS at, 1 AS n FROM ts_stat('SELECT 1 FROM pub' || 'lic.sensors')")
refused("another", query="SELECT length(TS_REWRITE('a'::tsquery, 'SELECT 1')::text) AS value, now() AS at, 1 AS n")
refused("a setting", query="SELECT length(set_config('role', 'none', true)) AS value, now() AS at, 1 AS n")
refused("no minimum", at_least=...)
refused("a minimum of nothing", at_least=0)
refused("a minimum that is yes", at_least=True)
refused("no figure", figure=...)
refused("a unit that is a number", figure={"unit": 3, "dp": 0})
refused("nine decimals", figure={"unit": "", "dp": 9})
refused("a model that is a word", figure={"unit": "", "dp": 0, "model": "yes"})
refused("two languages", says={"en": "a", "id": "b"})
refused("a word it cannot fill", says={**THREE, "en": "{value} frogs at {place}"})
refused("a beat nobody can read", beat="often")
refused("a beat that is no duration", beat="30d")
warned.clear()
assert [x["key"] for x in N.load([shelf("twice", GOOD, GOOD)])] == ["frogs"] and len(warned) == 1, warned
warned.clear()
assert len(N.load([shelf("crowd", *({**GOOD, "key": f"k{i}"} for i in range(6)))])) == N.MAX_PER_PACK and warned
warned.clear()
for bad in ("insights: 3\nlayers: []\n", "insights: [\n", "- a list\n"):
    N._said.clear()
    both_ = N.load([shelf("bad", text=bad), shelf("pond", GOOD)])
    assert [x["pack"] for x in both_] == ["pond"], (bad, both_)
assert warned, "a file that cannot be read says so"

row = {**got[0], "value": 1234.5, "n": 9, "when": NOW - timedelta(hours=3)}
p = N.build({"packs": [row]}, "community", NOW, TZ)
assert len(p) == 1 and set(p[0]) == {"key", "pack", "at", "figure", "says", "from", "opens"}, ("a pack's has no picture", p)
assert p[0]["pack"] == "pond" and p[0]["figure"] == {"value": 1234.5, "unit": "frogs", "dp": 0, "model": False}, p[0]
drawn = N.build({"packs": [{**row, "figure": {"unit": "", "dp": 0, "model": True}}]}, "home", NOW, TZ)
assert drawn[0]["figure"]["model"] is True, "a modelled figure says it is one"
assert p[0]["says"]["en"] == "1234 frogs were heard in 9 nights.", p[0]["says"]
assert p[0]["from"]["to"] == "2026-12-25" and p[0]["from"]["status"] == "on_time", p[0]["from"]
assert N.build({"packs": [{**row, "n": 4}]}, "home", NOW, TZ) == [], "four of the five it asked for"
assert N.build({"packs": [{**row, "when": NOW + timedelta(hours=3)}]}, "home", NOW, TZ) == [], "a forecast is not a record"
assert [x["key"] for x in N.build(with_(packs=[row]), "home", NOW, TZ)] == SEVEN + ["frogs"], "the node's own come first"
print("  a pack's own, and the wrong ones left out           ok")

# ── nothing here can write ──────────────────────────────────────────────────────
src = (ROOT / "app/insights.py").read_text()
assert not re.search(r"\bINSERT\b|\bUPDATE\s+\w+\s+SET\b|\bDELETE\s+FROM\b", src), "this file only reads"
print("ok")
