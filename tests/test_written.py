"""The writer of the report on demand (app/written.py): pure, from what the node already has, in English and Indonesian.

Run: PYTHONPATH=app python3 tests/test_written.py"""
import ast
import atexit
import copy
import json
import os
import re
import shutil
import string
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
TMP = Path(tempfile.mkdtemp())
atexit.register(shutil.rmtree, TMP, True)
shutil.copytree(ROOT / "packs", TMP, dirs_exist_ok=True)
shutil.copytree(ROOT / "tests" / "fixtures" / "packs-try", TMP, dirs_exist_ok=True)
os.environ.update(PACKS_DIR=str(TMP), NODE_VERSION="v0.94.0", DATABASE_URL="postgresql://x:x@127.0.0.1:1/x")

import settings  # noqa: E402

settings._cache = {"at": time.time() + 1e9, "rows": {}}


import could  # noqa: E402
import issues as I  # noqa: E402
import layers as L  # noqa: E402
import packs  # noqa: E402
import reading  # noqa: E402
import written  # noqa: E402
from issues import engine  # noqa: E402

fails: list[str] = []


def check(ok, msg):
    if not ok:
        fails.append(msg)


# ---------------------------------------------------------------- what the writer is given, all of it made up or a fixture
SNAP = json.loads((ROOT / "app/issues/fixtures/node1-2026-10-06-figures.json").read_text())
NOW = datetime.fromisoformat(SNAP["as_of"])
TZ = "Etc/GMT-8"
MANIFESTS = packs.manifests()
WHOLE = L.load(MANIFESTS)
DECL = I.load()
SAID = {d["key"]: d.get("could") or [] for d in WHOLE}


class _Settings:
    def __init__(self, **kw):
        self.kw = kw

    def get(self, k, d=""):
        return self.kw.get(k, d)

    def num(self, k, d=0):
        return float(self.kw.get(k, d))


BASE = engine.replay(SNAP, _Settings(NODE_ISSUES=",".join(sorted(DECL))), DECL)
BACK = "Back Room"                                     # a room of the house, by the name its keeper gave the sensor
INDOOR_ID, KIT_ID, ROOF_ID = "shellyht-a4b1", "kit-7f3a", "kit-9c01"
LAT, LON = 12.3456789, 98.7654321                      # nowhere in particular
CELL = "88000000001ffff"                               # not a real cell


ASKED = "Close the windows until the dust drops."


def iso(t):
    return t.astimezone(timezone.utc).isoformat()


def body():
    """The issues answer, with a room that opened something, three stations of its own and an inside reading to look for."""
    b = copy.deepcopy(BASE)
    hours = [iso(NOW.replace(minute=0, second=0, microsecond=0) - timedelta(hours=23 - i)) for i in range(24)]
    for key, outside, inside in (("air", 7.0, 41.7), ("heat", 29.0, 43.3)):
        i = b["issues"][key]
        line = i["line"]["value"]
        i["headline"] = "room"
        i["stack"]["room"].update(value=inside, n=1, provenance="measured")
        i["stack"]["yard"].update(value=outside, n=1, provenance="measured")
        i["series"] = {"room": [inside] * 24, "yard": [outside] * 20 + [line + 3, outside, outside, outside],
                       "ring": [None] * 24, "region": None}
        i["buckets"] = hours
    b["issues"]["heat"]["asking"] = []
    b["issues"]["air"]["asking"] = [{"event_id": 2, "since": iso(NOW - timedelta(hours=3)),
                                     "says": {"en": "an event open since 18:00 (warning)",
                                              "id": "kejadian terbuka sejak 18:00 (peringatan)"}}]
    b["events"] = {"open": [{"id": 1, "issue": "heat", "kind": "warning", "level": 1, "peak": 44.2, "line": 35,
                             "opened_at": iso(NOW - timedelta(hours=3)), "last_seen_at": iso(NOW), "cleared_at": None,
                             "rooms": [BACK, INDOOR_ID], "places": [], "action": {"id": "x", "text": f"Open {BACK}."},
                             "message": {"text": f"{BACK} is hot.", "ts": iso(NOW - timedelta(hours=3)), "sent": True},
                             "alerts": [1], "answer": None, "asking": True},
                            {"id": 2, "issue": "air", "kind": "warning", "level": 1, "peak": 80.0, "line": 55.4,
                             "opened_at": iso(NOW - timedelta(hours=3)), "last_seen_at": iso(NOW), "cleared_at": None,
                             "rooms": [], "places": [], "action": {"id": "a", "text": ASKED}, "message": None,
                             "alerts": [], "answer": None, "asking": True}], "recent": []}

    def station(sid, name, indoor, last_heard=None):
        row = {"sensor_id": sid, "name": name, "lat": LAT, "lon": LON, "local": True, "indoor": indoor, "kind": "sensor",
               "source": "own", "km": 0.0, "read": {}, "series": {}}
        return dict(row, last_heard=last_heard) if last_heard else row

    b["stations"] = [station(INDOOR_ID, INDOOR_ID, True), station(KIT_ID, BACK, True)]
    b["stations_silent"] = {"read": True, "within_days": 30,
                            "stations": [station(ROOF_ID, "Roof kit", False, iso(NOW - timedelta(days=2)))]}
    return b


def built(issues, kind, rows=None):
    """The /layers answer, each layer's `could` set to what its pack declares, as the route hands it over."""
    held = [dict(r, ts=datetime.fromisoformat(r["ts"]), nc=False) for r in SNAP["observations"]] if rows is None else rows   # as the database gives them
    out = L.build(WHOLE, issues, held, NOW, kind, tz=TZ, manifests=MANIFESTS)
    for layer in out["layers"]:
        layer["could"] = copy.deepcopy(SAID.get(layer["key"], []))
    return out


def figures_doc(cells=3, held=3, cells_total=7, **over):
    a = dict(latest={"buildings": (2459.0, "2026-10-01"), "sat_buildings": (5994.0, "2026-10-01"),
                     "green_share": (0.341, "2026-10-01"), "built_share": (0.076, "2026-10-01"), "roads_km": (58.48, "2026-10-01"),
                     "businesses_per_km2": (6.048, "2026-10-01"), "poi_food": (10.0, "2026-10-01"), "poi_retail": (3.0, "2026-10-01"),
                     "nearest_health_m": (948.3, "2026-10-01"), "lst_delta": (0.58, "2026-10-01")},
             hydro={"nearest": {"dist_m": 3555}, "basin": {"level12": {"up_area": 318.6, "endo": 0}, "level4": {"sub_area": 140534.8}}},
             energy={"grid": "somewhere", "share": {"low": 0.84, "high": 0.99}}, index=None, supply=None, labs=[3.4],
             labs_radius_km=50, air=(12, 45), held=held, cells_total=cells_total, yearly=[(2016, 3105.0), (2023, 5994.0)], today=NOW.date())
    a.update(over)
    doc = reading.shape(**a)
    doc["where"] = {"cells": cells}
    doc["credits"] = reading.owed(doc, MANIFESTS)
    return doc


class Cut(dict):
    reached = None


def cuts():
    b = Cut(schema="frame-v0", shape="buildings", unit="m", cells=3, outline=[[[0, 0], [100, 0], [0, 100]]],
            polygons=[[[[1, 1], [2, 2], [3, 1]]]], lines=[], note={"en": "A note.", "id": "Catatan."}, credit="Somebody's map")
    b.reached = 2
    return {"buildings": b}


NONE_KEPT = {"changed": {}, "added": {}, "off": [], "read": {}}


def report(kind="home", lang="en", rooms=True, issues=None, doc=None, kept=None, layers=None, pieces=None):
    b = issues if issues is not None else body()
    return written.write(kind, lang, rooms, layers if layers is not None else built(b, kind), b,
                         doc if doc is not None else figures_doc(), cuts() if pieces is None else pieces,
                         copy.deepcopy(kept or NONE_KEPT), NOW)


def dumped(r):
    return json.dumps(r, ensure_ascii=False)


ORDER = ["schema", "kind", "lang", "rooms", "written_at", "tz", "title", "where", "now", "last24", "do", "ask", "layers",
         "around", "hours", "ideas", "missing", "figures", "credits", "unread", "unread_text", "text"]
BOTH = [(k, l, r) for k in ("home", "community") for l in ("en", "id") for r in (True, False)]

# ---------------------------------------------------------------- the ten parts, both kinds, every layer
# a printed page carries no command and no key: nothing anybody would have to type into the machine
TYPED = re.compile(r"\bplanetai \w[\w-]*|\b[A-Z]{2,}_[A-Z_]+\b")
for kind, lang, rooms in BOTH:
    b = body()
    given = built(b, kind)
    before = copy.deepcopy((given, b))
    r = report(kind, lang, rooms, issues=b, layers=given)
    tag = f"{kind}/{lang}/{rooms}"
    check(not [(a, c) for i, a in enumerate(r["credits"]) for j, c in enumerate(r["credits"]) if i != j and a in c], f"{tag}: a credit is given twice")
    check(list(r) == ORDER, f"{tag}: the parts in order: {list(r)}")
    check(r["schema"] == "report-v1" and r["kind"] == kind and r["lang"] == lang and r["tz"] == TZ, f"{tag}: what it says it is")
    check(r["rooms"] is (rooms and kind == "home"), f"{tag}: rooms counts only in a house")
    check(r["written_at"] == iso(NOW.replace(microsecond=0)), f"{tag}: written_at {r['written_at']}")
    check((given, b) == before, f"{tag}: writing changes nothing it was given")
    check([x["key"] for x in r["layers"]] == [x["key"] for x in given["layers"]] and len(r["layers"]) >= 12, f"{tag}: every layer of /layers")
    check([x["colour"] for x in r["layers"]] == [x["colour"] for x in given["layers"]], f"{tag}: each layer keeps its own colour")
    for x in r["layers"]:
        check(x["name"] and (x["could"] and x["could"]["text"] or x["reason"]), f"{tag}: {x['key']} has a suggestion or says why not")
        check(x["figure"] or x["reason"] or x["line"], f"{tag}: {x['key']} says something")
    check([a["id"] for a in r["around"]] == ["region", "land", "needs", "behaviour", "street"], f"{tag}: the five parts of the place around")
    check(all(a["title"] and a["text"] for a in r["around"]), f"{tag}: each part of the place around says something")
    check(len(r["ideas"]) == 6 and all(i["title"] and i["why"] and i["first_step"] and i["layer"] for i in r["ideas"]), f"{tag}: six ideas, each tied to a layer")
    check([h["key"] for h in r["hours"]] == ["air", "heat"] and all(len(h["values"]) == 24 and h["title"] and h["unit"] for h in r["hours"]), f"{tag}: the day hour by hour")
    check(r["title"] and r["now"] and r["last24"] and r["do"]["text"] and r["where"]["text"] and r["missing"], f"{tag}: no part is empty")
    where_from = {"en": ("house", "street"), "id": ("rumah", "jalan")}[lang][0 if rooms and kind == "home" else 1]
    if lang in ("en", "id") and kind == "home":
        check(all(where_from in h["title"] for h in r["hours"]), f"{tag}: the day hour by hour says whose readings it shows ({[h['title'] for h in r['hours']]})")
    check((r["ask"] is None) == (kind == "community"), f"{tag}: only a house is asked to ask")
    check(r["text"] == written.plain(r), f"{tag}: the text is the same report again")
    if (kind, lang) == ("community", "en"):
        wet = next(x for x in r["layers"] if x["key"] == "water")
        check(wet["reason"] == "No elevation for this point yet, or no forecast. " + written.W["who_can"]["en"],
              f"{tag}: a reason keeps what it says and drops what has to be typed: {wet['reason']!r}")
        short = built(body(), kind)
        next(x for x in short["layers"] if x["key"] == "water")["reason"] = {"en": "earth: nothing cached yet, planetai run earth fetch"}
        said = next(x for x in report(kind, lang, rooms, layers=short)["layers"] if x["key"] == "water")["reason"]
        check(said == written.W["not_here"]["en"] + " " + written.W["who_can"]["en"], f"{tag}: and one that is nearly all command is said whole: {said!r}")
    at = [r["text"].find(written.heading(p, lang)) for p in written.PARTS]
    check(all(n >= 0 for n in at) and at == sorted(at), f"{tag}: the ten headings in order in the text: {at}")
    check(not TYPED.search(r["text"]), f"{tag}: no command and no setting to type is printed: {TYPED.findall(r['text'])}")
    for x in r["layers"]:
        check(isinstance(x["name"], str) and not x["name"].startswith("{"), f"{tag}: {x['key']} is named in the reader's language")
        theirs = [t[lang] for t in next(g for g in given["layers"] if g["key"] == x["key"])["lines"] or []]
        want = " ".join(t if t[-1:] in ".!?\u2026" else t + "." for t in theirs)
        check(x["line"] == want or (x["key"] in ("air", "heat") and not r["rooms"]),
              f"{tag}: {x['key']}, each sentence of the line ends: {x['line']!r}")
    for x in r["now"] + r["last24"] + [r["do"]["text"], r["title"]] + [x["name"] for x in r["layers"]] + [i["title"] for i in r["ideas"]] + r["missing"]:
        check(x in r["text"], f"{tag}: the text holds {x!r}")
print("  ten parts in order, every layer with a suggestion or why not, for both kinds in both languages")

# ---------------------------------------------------------------- figures
MONTHS = "January February March April May June July August September October November December " \
         "Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember".split()
FIXED = [r"\b\d{1,2}:\d{2}\b", rf"\b\d{{1,2}} (?:{'|'.join(MONTHS)}) \d{{4}}\b", r"\d{4}-\d{2}-\d{2}", r"PM ?2\.5", r"PM ?10",
         r"CO2", r"\b24 (?:hours|jam)\b", r"\b30 (?:days|hari)\b", r"\b7 cells\b", r"\b7 sel\b", r"km2", r"km²", r"m³",
         r"\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Mei|Jun|Jul|Aug|Agu|Sep|Oct|Okt|Nov|Dec|Des)\b(?: \d{4})?",
         rf"\b(?:{'|'.join(MONTHS)}|Jan|Feb|Mar|Apr|May|Mei|Jun|Jul|Aug|Agu|Sep|Oct|Okt|Nov|Dec|Des) \d{{4}}\b",
         r"\b(?:the year|tahun) \d{4}\b"]


def numbers(text):
    for pattern in FIXED:
        text = re.sub(pattern, " ", text)
    return [float(n.replace(",", "")) for n in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", text)]


check(written.once(["A · B", "B", "© OSM contributors", "map: © OSM contributors, ODbL", "ESA · A"])
      == ["A", "B", "map: © OSM contributors, ODbL", "ESA"], "each credit is given once, in its fullest words")

for kind, lang, rooms in BOTH:
    b = body()
    given = built(b, kind)
    r = report(kind, lang, rooms, issues=b, layers=given)
    tag = f"{kind}/{lang}/{rooms}"
    held = {float(f["value"]) for f in r["figures"]}
    said = r["text"]
    for credit in r["credits"]:                              # a licence's own words, years and all, are not figures
        said = said.replace(credit, " ")
    for n in numbers(said):
        check(n in held, f"{tag}: the number {n:g} in the text is not among the figures")
    check(all(set(f) == {"name", "value", "unit", "at", "state", "model"} and f["name"] and isinstance(f["model"], bool) for f in r["figures"]),
          f"{tag}: each figure has a name, a value, a unit, a date, a state and whether it is modelled")
    check(len({(f["name"], f["value"], f["unit"]) for f in r["figures"]}) == len(r["figures"]), f"{tag}: no figure twice")
    for x, src in zip(r["layers"], given["layers"]):
        theirs, mine = src["figure"], x["figure"]
        inside = src["issue"] in ("air", "heat")            # their headline is the house, in this body
        if theirs and (r["rooms"] or not inside):
            check(mine and (mine["value"], mine["unit"], mine["dp"], mine["model"]) == (theirs["value"], theirs["unit"], theirs["dp"], theirs["model"]),
                  f"{tag}: {x['key']} carries the figure /layers has: {mine} against {theirs}")
        elif theirs:
            outside = b["issues"][src["issue"]]["stack"]["yard"]["value"]
            check(mine and mine["value"] == outside and (mine["unit"], mine["dp"]) == (theirs["unit"], theirs["dp"]),
                  f"{tag}: {x['key']} takes the reading from outside when the rooms are left out: {mine}")
r = report(kind="home", rooms=False)
check("41.7" not in dumped(r) and "43.3" not in dumped(r), "without the rooms, no inside reading is anywhere")
peak = next(h for h in body()["issues"]["air"]["buckets"][-4:])
want = datetime.fromisoformat(peak).astimezone(ZoneInfo(TZ)).strftime("%H:00")
check(any(want in s for s in r["last24"]), f"the highest hour is said in the node's time: {want} in {r['last24']}")
check(NOW.astimezone(ZoneInfo(TZ)).strftime("%H:%M") in r["title"], f"the title has the node's clock: {r['title']}")
com = report(kind="community")
totals = figures_doc()
totals["area"] = {"cells": [CELL], "sensors": 4, "metrics": {body()["issues"]["air"]["metric"]:
                  {"latest": 13.4, "latest_at": iso(NOW), "mean_24h": 11.2, "n": 96}}}
com = report(kind="community", doc=totals)
behaviour = next(a for a in com["around"] if a["id"] == "behaviour")["text"]
check(any("13" in s and "11" in s for s in behaviour), f"a community gets the totals over its cells: {behaviour}")
check(sum("all the cells" in f["name"] for f in com["figures"]) == 2 and CELL not in dumped(com), "under their own names, and no cell id")
check(not any("all the cells" in f["name"] for f in report(kind="home", doc=totals)["figures"]), "a house report has no community totals")
check("\n  Air across all the cells this node holds: " in com["text"], "a layer's name opens its sentence, never sits capitalised inside it")
for lang, line in (("en", "measures in 12 of its 19 cells."), ("id", "mengukur di 12 dari 19 selnya.")):
    wide = report("community", lang, doc=figures_doc(held=12, cells_total=19))
    check(line in wide["text"], f"a community node counts its own cells, not a house's seven ({lang})")
    check({12.0, 19.0} <= {float(f["value"]) for f in wide["figures"]}, f"both counts are among the figures ({lang})")
numeric = {k for k, form in reading.FORM.items() if form != "s"}
check(numeric == set(written.FACTS), f"every figure of the place has a name to be read by: {sorted(numeric ^ set(written.FACTS))}")
for key, words in written.FACTS.items():
    for lang in ("en", "id"):
        name = words[lang]
        check(name and "_" not in name and name.lower() != key.replace("_", " "), f"{key} is named in words ({lang}): {name!r}")
    check(words["en"] != words["id"], f"{key} is named in both languages")
check(len({w["en"] for w in written.FACTS.values()}) == len({w["id"] for w in written.FACTS.values()}) == len(written.FACTS), "no two share a name")
for lang in ("en", "id"):
    rows = {f["name"]: f for f in report(lang=lang)["figures"]}
    for key, value, unit in (("poi_food", 10, ""), ("roads_km", 58, "km"), ("green_share", 34, "%"), ("heat_delta_c", 0.6, "°C")):
        row = rows.get(written.FACTS[key][lang])
        check(row and (row["value"], row["unit"]) == (value, unit) and row["state"] == "held", f"{key} under its name, with its unit ({lang}): {row}")
    said = [f for f in report(lang=lang, rooms=False)["figures"] if re.search(r" (?:at|pukul) \d\d:\d\d$", f["name"])]
    check(len(said) == 48 and len({f["name"] for f in said}) == 48, f"each hour of the two layers is a row of its own ({lang}): {len(said)}")
    for f in said:
        check(f["name"].endswith(datetime.fromisoformat(f["at"]).astimezone(ZoneInfo(TZ)).strftime("%H:%M")), f"an hour's row is dated at that hour: {f}")
cool = figures_doc(latest={"lst_delta": (-0.58, "2026-10-01")})
row = next(f for f in report(doc=cool)["figures"] if f["name"] == written.FACTS["heat_delta_c"]["en"])
check(row["value"] == -0.6, f"ground cooler than the land around it keeps its sign: {row}")
bare = body()
bare["issues"]["air"]["buckets"] = []
check(any(f["name"].endswith("one of the last 24 hours") for f in report(issues=bare, rooms=False)["figures"]), "an hour nobody dated says only that it is one of the last 24")
print("  every number in the text is among the figures, and each is the one /layers has")

OSM, GOOGLE, EMBER = "OpenStreetMap", "Google Open Buildings", "Ember"
none = dict(hydro=None, energy=None, labs=None, air=None, yearly=[])
said = figures_doc(latest={"buildings": (2459.0, "2026-10-01")}, **none)["credits"]
check(len(said) == 1 and OSM in said[0] and GOOGLE not in said[0], f"what the public map gave credits the map alone: {said}")
said = figures_doc(latest={"sat_buildings": (5994.0, "2026-10-01")}, **none)["credits"]
check(len(said) == 1 and GOOGLE in said[0] and OSM not in said[0], f"what the satellite counted credits the satellite's alone: {said}")
said = figures_doc(latest={"osm_building_coverage": (0.41, "2026-10-01")}, **none)["credits"]
check(any(OSM in x for x in said) and any(GOOGLE in x for x in said), f"a figure out of two sources credits both: {said}")
power = {"grid": "somewhere", "share": {"low": 0.84, "high": 0.99}}
said = figures_doc(latest={}, **{**none, "energy": {**power, "attribution": ["Ember Yearly Electricity Data (CC BY 4.0)"]}})["credits"]
check(said == ["Ember Yearly Electricity Data (CC BY 4.0)"], f"the power's figure credits what it was read from: {said}")
said = figures_doc(latest={}, **{**none, "energy": power})["credits"]
check(any(EMBER in x for x in said), f"and the pack's own line when the reading names nobody: {said}")
said = figures_doc(latest={}, **{**none, "labs": [12.0]})["credits"]
check(said == ["Fab Lab Network directory, fablabs.io, via the Fab Foundation's Fab Lab Network Data archive"], f"the labs' figure has its short credit: {said}")
check(not any("fablabs" in x for x in figures_doc(latest={"buildings": (2459.0, "2026-10-01")}, **none)["credits"]), "and nobody else's figure carries it")
for m in MANIFESTS:
    for one in m.get("credits") or []:
        check(isinstance(one.get("credit"), str) and one["credit"].strip() and set(one.get("facts") or []) <= {k for k, v in reading.PACK_OF.items() if v == m["id"]} and one.get("facts"),
              f"{m['id']}: each credit has its words and the figures it is for: {one}")
    if m.get("credits"):
        said = [k for one in m["credits"] for k in one["facts"]]
        check(set(said) == {k for k, v in reading.PACK_OF.items() if v == m["id"]}, f"{m['id']}: no figure of its own is left without a credit: {sorted(set(k for k, v in reading.PACK_OF.items() if v == m['id']) - set(said))}")

# ---------------------------------------------------------------- rooms
r = report(rooms=True)
check(BACK in r["text"], f"with the rooms, the room that opened something is named: {r['last24']}")
check(r["do"] == {"text": f"Open {BACK}.", "layer": "heat"}, f"one thing to do is the first thing the node asks: {r['do']}")
two = body()
two["issues"]["air"]["headline"] = "yard"
check(report(rooms=False, issues=two)["do"] == {"text": ASKED, "layer": "air"}, "without the rooms, the first one that names none is said")
check(any("1" in s for s in r["last24"]) and INDOOR_ID not in dumped(r), "a sensor with no name of its own is never printed")
for lang in ("en", "id"):
    for other in (report(lang=lang, rooms=False), report("community", lang, True), report("community", lang, False)):
        check(BACK not in dumped(other), f"no room is named: {other['kind']}/{lang}")
check("Close the windows" not in dumped(report(rooms=False)), "without the rooms, nothing the node asked of the house")
print("  rooms are named only in a house that asked for them")

# ---------------------------------------------------------------- nothing that places the node or names a device
for kind, lang, rooms in BOTH:
    r = report(kind, lang, rooms)
    out, tag = dumped(r), f"{kind}/{lang}/{rooms}"
    for secret in (INDOOR_ID, KIT_ID, ROOF_ID, "Roof kit", str(LAT), str(LON), "12.34", "98.76", CELL):
        check(secret not in out, f"{tag}: {secret!r} is in the answer")
    check(not re.search(r"\b8[0-9a-f]{14}\b", out), f"{tag}: something shaped like a cell id")
    plain = dumped({k: v for k, v in r.items() if k not in ("where", "layers", "hours")})
    check(not re.search(r"-?\d{1,3}\.\d{4,}", plain), f"{tag}: something shaped like a coordinate")
check(report()["where"]["cells"] == 3 and report()["where"]["reached"] == 2, "the cells it covers and how many the public map reaches")
check(report()["where"]["outline"] == [[[0, 0], [100, 0], [0, 100]]] and report()["where"]["drawing"]["cuts"]["buildings"]["unit"] == "m", "the drawing")
check("Somebody's map" in report()["credits"], "the map is credited")
print("  no sensor id, station name, coordinate or cell id leaves")

# ---------------------------------------------------------------- one thing to do
STILL = {"en": "Something is still open on the node. The Now page shows what it is.",
         "id": "Masih ada yang terbuka di node. Halaman Sekarang menunjukkan apa itu."}


def outside(action=ASKED, rooms=(), asks=True, alert=False, community=False):
    """The air reads outside, and one thing is open about it, as the node would send it."""
    b = body()
    b["issues"]["air"]["headline"] = "yard"
    b["events"]["open"] = [e for e in b["events"]["open"] if e["id"] == 2]
    event = b["events"]["open"][0]
    event.update(action={"id": "a", "text": action} if action and not community else None,
                 rooms=list(rooms), asking=asks and not community)
    if not asks or community:       # answered, or a node that asks nobody
        b["issues"]["air"]["asking"] = []
    if alert:                       # the rules engine: an alert is open and no event stands for it
        b["events"] = {"engine": "rules", "open": [], "recent": []}
        b["issues"]["air"]["asking"] = [{"alert_id": 7, "since": iso(NOW), "says": {"en": "asked at 21:00, and still true",
                                         "id": "diminta pada 21:00, dan masih berlaku"}, "how": {"en": "Reply /act 7.", "id": "Balas /act 7."}}]
    return b


for rooms in (True, False):
    r = report(rooms=rooms, issues=outside())
    check(r["do"]["text"] == ASKED and r["do"]["layer"] == "air", f"home/{rooms}: the event's action is the thing to do: {r['do']}")
    for lang in ("en", "id"):
        r = report(lang=lang, rooms=rooms, issues=outside(alert=True))
        check(r["do"] == {"text": STILL[lang], "layer": "air"}, f"home/{rooms}/{lang}: an alert has no words to repeat: {r['do']}")
        r = report("community", lang, rooms, issues=outside(community=True))
        check(r["do"] == {"text": STILL[lang], "layer": "air"}, f"community/{rooms}/{lang}: asks nobody, and says what is open: {r['do']}")
for named in ("Open Back Room.", f"Open {BACK.lower()}.", "Look at the Roof kit.", f"Look at {KIT_ID}."):
    r = report(rooms=False, issues=outside(named))
    check(r["do"]["text"] == STILL["en"] and BACK.lower() not in dumped(r).lower(), f"{named!r} names something, so it is not said: {r['do']}")
r = report(rooms=False, issues=outside("Keep the house shut.", rooms=[BACK]))
check(r["do"]["text"] == STILL["en"], f"raised on a room, so its words stay in the house: {r['do']}")
check(report(issues=outside("Keep the house shut.", rooms=[BACK]))["do"]["text"] == "Keep the house shut.", "with the rooms, it is said")
r = report(issues=outside(asks=False))
check("gone quiet" in r["do"]["text"], f"an answered one is not asked again: {r['do']}")
quiet = report(rooms=False, issues=outside(asks=False))["do"]["text"]
check("gone quiet" in quiet, f"with nothing asked, an outdoor sensor of its own that stopped is what there is to do: {quiet}")


def dirty(yard=137.0, ring=None, silent=True):
    """Nothing open and nothing asked, with a value for the air outside now."""
    b = outside(asks=False)
    b["events"]["open"] = []
    for issue in b["issues"].values():
        issue["asking"], issue["open_asks"] = [], []
    b["issues"]["air"]["stack"]["yard"]["value"] = yard
    b["issues"]["air"]["stack"]["ring"]["value"] = ring
    if not silent:
        b["stations_silent"]["stations"] = []
    return b


WHERE = {"en": {"yard": "outside, at this node's own sensors, ", "ring": "outside, at the stations around, "},
         "id": {"yard": "di luar, di sensor milik node ini, ", "ring": "di luar, di stasiun sekitar, "}}
OVER = {"en": "is over its line right now", "id": "sedang di atas garis batasnya"}
for kind, lang, rooms in BOTH:
    for held, where in ((dirty(), "yard"), (dirty(yard=7.0, ring=137.0), "ring")):
        r = report(kind, lang, rooms, issues=held)
        check(WHERE[lang][where] + OVER[lang] in r["do"]["text"] and r["do"]["layer"] == "air",
              f"{kind}/{lang}/{rooms}: dirty air at {where} is what there is to say, and it says whose reading that is: {r['do']}")
    # the day behind it says whose readings it counted too: this node's own when it has them, the stations' when not
    away = body()
    air = away["issues"]["air"]
    air["series"]["ring"], air["series"]["yard"] = air["series"]["yard"], air["series"]["ring"]
    calm = body()
    calm["issues"]["air"]["series"]["yard"] = [1.0] * 24
    for held, where, what in ((body(), "yard", "over"), (away, "ring", "over"), (calm, "yard", "under")):
        said = " ".join(report(kind, lang, rooms, issues=held)["last24"])
        check(WHERE[lang][where] + {"over": {"en": "was over", "id": "melewati"}, "under": {"en": "stayed under", "id": "tetap di bawah"}}[what][lang] in said,
              f"{kind}/{lang}/{rooms}: the last 24 hours, {what} at {where}: {said}")
r = report(issues=dirty(yard=7.0, silent=False))
check(r["do"]["text"].startswith("Nothing today.") and r["do"]["layer"] is None, f"clean outside and nothing open: {r['do']}")
print("  the thing to do is the node's own action, and never the time it was asked at")

# ---------------------------------------------------------------- unread
r = report()
shown = [x["could"] for x in r["layers"] if x["could"]] + r["ideas"]
check(r["unread"] == len(shown) and r["unread"] > 0 and r["unread_text"] and r["unread_text"] in r["text"], f"nothing is read yet: {r['unread']} of {len(shown)}")
check(all(x["read"] is False for x in shown), "each says it is unread")
kept = copy.deepcopy(NONE_KEPT)
for x in r["layers"]:
    if x["could"]:
        said = next(s for s in could.merged(x["key"], SAID.get(x["key"], []), kept) if s["id"] == x["could"]["id"])
        kept["read"][f"{x['key']}/{said['id']}"] = {"on": "2026-10-01", "hash": could.fingerprint(said["say"])}
some = report(kept=kept)
check(some["unread"] == 6 and some["unread_text"] and some["unread_text"] != r["unread_text"], f"some are read: {some['unread']} {some['unread_text']}")
for idea in could.ideas_from(figures_doc(), {x["key"] for x in r["layers"]}):
    kept["read"][f"ideas/{idea['id']}"] = {"on": "2026-10-01", "hash": could.idea_hash(idea)}
done = report(kept=kept)
check(done["unread"] == 0 and done["unread_text"] is None and all(i["read"] for i in done["ideas"]), f"all are read: {done['unread']} {done['unread_text']}")
changed = copy.deepcopy(kept)
changed["off"] = [f"air/{next(x for x in r['layers'] if x['key'] == 'air')['could']['id']}"]
check(next(x for x in report(kept=changed)["layers"] if x["key"] == "air")["could"]["id"] != next(x for x in r["layers"] if x["key"] == "air")["could"]["id"],
      "a sentence the household switched off is not used")
print("  what nobody has read is counted, and the line about it goes when it is read")

# ---------------------------------------------------------------- an empty node
empty_issues = {"issues": {}, "order": [], "events": {"open": [], "recent": []}, "stations": []}
empty_doc = reading.shape(latest={}, hydro=None, energy=None, index=None, supply=None, labs=None, labs_radius_km=50, air=None,
                          held=None, yearly=[], today=NOW.date())
empty_doc["where"], empty_doc["credits"] = {"cells": 0}, []
for kind, lang, rooms in BOTH:
    r = report(kind, lang, rooms, issues=empty_issues, doc=empty_doc, layers=built(empty_issues, kind, rows=[]), pieces={})
    tag = f"empty {kind}/{lang}/{rooms}"
    check(list(r) == ORDER, f"{tag}: ten parts")
    check(r["where"]["text"] and r["where"]["cells"] == 0 and r["where"]["outline"] == [] and r["where"]["drawing"] == {}, f"{tag}: where")
    check(r["now"] and r["last24"] and r["do"]["text"] and r["do"]["layer"] is None, f"{tag}: now, the day and what to do")
    check(all(x["reason"] or x["could"] for x in r["layers"]) and all(x["figure"] is None for x in r["layers"]), f"{tag}: every layer says no figure")
    check(len(r["hours"]) == 1 and r["hours"][0]["reason"] and r["hours"][0]["values"] == [], f"{tag}: no hours, and it says so: {r['hours']}")
    check(len(r["ideas"]) == 6 and r["missing"] and all(a["text"] for a in r["around"]), f"{tag}: what is missing")
    steps = [i["first_step"] for i in r["ideas"]]
    check(written.W["first_step_who"][lang] in steps, f"{tag}: an idea waiting on the machine says who can add it: {steps}")
    keeper = written.W["missing_who"][lang]
    check(r["missing"].count(keeper) == 1 and r["missing"][-1] == keeper, f"{tag}: who can add what takes the machine is said once, at the end")
    check(r["figures"] == [] and r["credits"] == [] and r["text"], f"{tag}: nothing to credit")
    check(all(written.heading(p, lang) in r["text"] for p in written.PARTS), f"{tag}: all ten headings")
    check(not numbers(r["text"]), f"{tag}: no number without a figure: {numbers(r['text'])}")
    check(not TYPED.search(r["text"]), f"{tag}: no command and no setting to type is printed: {TYPED.findall(r['text'])}")
print("  a node with nothing still writes ten parts, each saying what is missing")


# ---------------------------------------------------------------- both languages
def slots(s):
    return sorted({f for _, f, _, _ in string.Formatter().parse(s) if f})


for key, words in written.W.items():
    check(set(words) == {"en", "id"} and all(words.values()), f"written.W[{key}] has both languages")
    check(slots(words["en"]) == slots(words["id"]), f"written.W[{key}] has the same slots in both: {slots(words['en'])} {slots(words['id'])}")
templates = []
for node in ast.walk(ast.parse((ROOT / "app/reading.py").read_text())):
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" and node.args and isinstance(node.args[0], ast.Constant):
        templates.append(node.args[0].value)
tables = [*templates, reading.NOTHING, *[h for _, h in reading.SECTIONS], *reading.FILL.values(), *[g[0] for g in reading.GAPS],
          *[g[2][1] for g in reading.GAPS if g[2]]]
check(len(templates) >= 30, f"the reading's sentences go through tr(): {len(templates)}")
for s in tables:
    check(s in reading.ID, f"no Indonesian for {s!r}")
    check(s not in reading.ID or slots(s) == slots(reading.ID[s]), f"Indonesian has other slots than {s!r}")
doc = figures_doc()
have = {x["key"] for x in built(body(), "home")["layers"]}
en, idn = reading.rules(doc, have=have, least=6), reading.rules(doc, have=have, least=6, lang="id")
check(reading.rules(doc, have=have) == reading.rules(doc, have=have, lang="en"), "English is what it was")
check([s["id"] for s in en["sections"]] == [s["id"] for s in idn["sections"]] and en["sections"] != idn["sections"], "the same reading in Indonesian")
check([a["id"] for a in en["avenues"]] == [a["id"] for a in idn["avenues"]] and len(en["avenues"]) == 6, "the same six ideas")
for a, b in zip(en["avenues"], idn["avenues"]):
    check(a["title"] != b["title"] and a["why"] != b["why"] and a["first_step"] != b["first_step"], f"idea {a['id']} is translated")
for a, b in zip(en["sections"], idn["sections"]):
    check(not set(a["lines"]) & set(b["lines"]), f"section {a['id']} has a line left in English: {set(a['lines']) & set(b['lines'])}")
r_id = report(lang="id")
for words in written.W.values():
    if not slots(words["en"]) and words["en"] != words["id"]:
        check(words["en"] not in r_id["text"], f"English in the Indonesian report: {words['en']!r}")
print("  every sentence exists in English and in Indonesian")

# ---------------------------------------------------------------- a community's map has its own figures for every cell
def square(x, y, side):
    ring = [[x, y], [x + side, y], [x + side, y + side], [x, y + side]]
    return ring + ring[:1]


def shape(name, rings, polygons, held, credit="© OpenStreetMap contributors (ODbL)"):
    got = Cut(schema="frame-v0", shape=name, unit="m", cells=len(rings), outline=rings, polygons=polygons, lines=[],
              note={"en": "A note.", "id": "Catatan."}, credit=credit)
    got.held_at = held
    return got


# nineteen places, the last still being fetched. The first is four times the others, so that the area's share and the
# mean of the places cannot come out alike. Each roof is a square inside its place.
RINGS = [square(0, 0, 200)] + [square(1000 + 200 * i, 0, 100) for i in range(18)]
ROOFS = [square(10, 10, 160)] + [square(1010 + 200 * i, 10, 10) for i in range(16)]     # the eighteenth has none
ROOFS.append(square(1010 + 200 * 17, 10, 90))              # a shape standing where nothing is held yet counts nowhere
GREEN = [square(1010, 40, 50)]
HELD = list(range(18))


def nineteen(**more):
    got = {"buildings": shape("buildings", RINGS, ROOFS, HELD), "green": shape("green", RINGS, GREEN, HELD), **more}
    for c in got.values():
        c.reached = len(HELD)
    return got


def community(lang="en", pieces=None, held=19):
    doc = figures_doc()
    doc["where"] = {"cells": held}
    return report(kind="community", lang=lang, doc=doc, pieces=nineteen() if pieces is None else pieces)


for lang in ("en", "id"):
    w = community(lang)["where"]
    places = w.get("places") or []
    check(len(places) == 19, f"one place for every cell, in the order of the outline: {len(places)}")
    places = places or [{"state": None}] * 19
    check(sum(1 for p in places if p["state"] == "map") == 18, "eighteen places have figures")
    check([p["state"] for p in places][-1:] == ["waiting"], "and the one with nothing held says it is waiting")
    last = places[-1] if places else {}
    check(set(last) == {"state", "text"} and ("fetched" if lang == "en" else "diambil") in last.get("text", ""),
          f"it says so in the report's language and has no figure, not even a zero: {last}")
    check(places[0] == {"state": "map", "roof": 64, "green": 0}, f"a place's figures are its own: {places[:1]}")
    check(places[1] == {"state": "map", "roof": 1, "green": 25}, f"and the next one's: {places[1:2]}")
    check(places[18 - 1] == {"state": "map", "roof": 0, "green": 0}, "a cell that is held and has no roof says none")
    own = [p["roof"] for p in places if "roof" in p]
    total = (160 * 160 + 16 * 100) / (200 * 200 + 17 * 100 * 100) * 100
    ground = w.get("ground") or {}
    check(ground.get("roof") == round(total, 1) and ground.get("roof") != round(sum(own) / len(own), 1),
          f"the area's roof share is the area's own and not the mean of the places: {ground}")
    names = {f["name"]: f for f in community(lang)["figures"]}
    roof = names.get(written.W.get("roof_figure", {}).get(lang)) or {}
    check(roof.get("value") == ground.get("roof") and roof.get("unit") == "%" and roof.get("state") == "cached",
          f"and it is among the figures: {roof}")
    check(roof.get("model") is False, "roofs off the public map alone are not modelled")

seen = shape("buildings", RINGS, ROOFS, HELD, "© OpenStreetMap contributors (ODbL) · Google Open Buildings (CC BY 4.0)")
r = community(pieces=nineteen(buildings=seen))
check((r["where"].get("places") or [{}])[0].get("model") is True and r["where"].get("ground", {}).get("model") is True, "a roof a model found says so")
check({f["name"]: f for f in r["figures"]}.get(written.W.get("roof_figure", {}).get("en"), {}).get("model") is True, "and so does its figure")

r = community(pieces={"green": nineteen()["green"]})
check((r["where"].get("places") or [{}, {}])[1] == {"state": "map", "green": 25} and "roof" not in r["where"].get("ground", {"roof": 0}),
      f"a shape the node lacks gives no figure and no zero: {r['where'].get('places', [])[1:2]}")
r = community(pieces=nineteen(buildings=shape("buildings", RINGS, [square(1010, 10, 1)], HELD)))
check(r["where"]["places"][1]["roof"] == 0.1, f"a roof too small to count still is not none: {r['where']['places'][1]}")

r = community(pieces={})
check(r["where"].get("places") == [] and r["where"].get("ground") == {}, "no map, no places")

r = report(pieces=nineteen())
check("places" not in r["where"] and "ground" not in r["where"] and list(r["where"]) == ["cells", "reached", "outline", "drawing", "text"],
      "a house's report is as it was")

whole = dumped(community())
check(not re.search(r"\b8[0-9a-f]{14}\b", whole) and CELL not in whole, "no cell id in the answer")
keys = set(re.findall(r'"(\w+)":', whole))
check(not keys & {"lat", "lon", "latitude", "longitude", "tile", "sensor_id", "cell", "h3", "held_at"},
      f"no coordinate, cell, tile or sensor in the answer: {keys}")
check(all(set(p) <= {"state", "roof", "green", "model", "text"} for p in community()["where"].get("places", [{"missing": 1}])),
      "a place holds what the map says of it and nothing a sensor read")
print("  every cell of a community has its own figures, and the area keeps its own")

if fails:
    print(f"\n{len(fails)} failed:")
    for f in dict.fromkeys(fails):
        print("  -", f)
    sys.exit(1)
print("  all passed")
