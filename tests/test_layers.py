"""The layers: what a node holds, each with its figure, its age and whether it can be used.

  · a layer that is wrong is left out alone, with its reason said once
  · the invented packs in tests/fixtures/packs-try/ all stand except the two the node refuses
  · an issue nobody declared a layer for still gets one, and every layer with an issue says what /issues says
  · no reading, a reading from tomorrow and a non-commercial reading are told as they are

Run: PYTHONPATH=app python3 tests/test_layers.py
"""
import atexit
import json
import logging
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))

TMP = Path(tempfile.mkdtemp())
atexit.register(shutil.rmtree, TMP, True)
for src in (ROOT / "packs", ROOT / "tests/fixtures/packs-try"):
    for d in src.iterdir():
        if d.is_dir():
            shutil.copytree(d, TMP / d.name, ignore=shutil.ignore_patterns("__pycache__"))
os.environ["PACKS_DIR"] = str(TMP)
os.environ["NODE_VERSION"] = "v0.94.0"
os.environ["DATABASE_URL"] = "postgresql://x:x@127.0.0.1:1/x"

import yaml                  # noqa: E402

import settings              # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {}}
import frame                 # noqa: E402
import layers as L           # noqa: E402
import packs                 # noqa: E402
import issues as I           # noqa: E402
from issues import engine    # noqa: E402

logging.disable(logging.CRITICAL)

WHOLE = L.load(packs.manifests())
KEYS = [x["key"] for x in WHOLE]

# --- the closed lists ---------------------------------------------------------------------------
assert list(L.GROUPS) == ["sky", "air", "plants", "built", "water", "soil", "ground"]
assert list(L.COLOURS) == "sky satellite heat air plants built energy land sea water soil ground".split()
assert list(L.KINDS) == ["streams", "hexagons", "outlines", "contours", "picture", "rings"]
assert list(L.SHAPES) == ["buildings", "green", "roads", "water", "contours", "streams", "picture"]
assert L.SHAPES == frame.SHAPES, "a shape a pack may declare is a shape the node can cut, and the other way round"

# --- the whole set ------------------------------------------------------------------------------
LONG = "a-very-long-key-" * 6 + "end"
INVENTED = {"noise": "try-noise", "birds": "try-birds", "garden-soil": "try-beds", "compost": "try-beds",
            "channel-seven": "try-blank", "motions": "try-council", "turnout": "try-council",
            "minutes": "try-council", "tide": "try-tide", LONG: "try-longname", "lamps": "try-nobody",
            "benches": "try-nobody"}
got = {x["key"]: x["pack"] for x in WHOLE}
assert got["soil"] is None, got
assert {k: got.get(k) for k in INVENTED} == INVENTED, got
assert not {"later", "unread", "phantom"} & set(got), got
assert len(KEYS) == len(set(KEYS)), KEYS
assert [x["key"] for x in L.load(packs.manifests())] == KEYS, "the same packs gave a different order"
assert [x["key"] for x in L.load(list(reversed(packs.manifests())))] == KEYS, "the order of the manifests mattered"
print("  the invented packs stand, a pack that is refused or unreadable is absent, the order is the same twice")

# app/ is copied into the image and never mounted, so the node's own layers reach a node only by being named there
copied = {w for line in (ROOT / "app/Dockerfile").read_text().splitlines() if line.startswith("COPY ")
          for w in line.split()[1:-1]}
assert "layers.yml" in copied, "app/Dockerfile: a node built from it has no layers of its own"

# --- a bad layer is left out alone --------------------------------------------------------------
GOOD = {"key": "good", "name": {"en": "G", "id": "G", "es": "G"}, "group": "sky", "colour": "sky",
        "drawing": {"kind": "hexagons"}}


def pack_with(text: str, pid: str = "t", issue: bool = False, wild: bool = False, folder: str | None = None) -> dict:
    top = Path(tempfile.mkdtemp(dir=TMP.parent, prefix="layer-"))
    atexit.register(shutil.rmtree, top, True)
    d = top / (folder or pid)                       # the node knows a pack by its folder
    d.mkdir()
    (d / "layers.yml").write_text(text)
    if issue:
        (d / "issue.yml").write_text("key: mine\n")
    if wild:
        (d / ".wild").write_text("")
    return {"id": pid, "path": str(d), "metrics": ["m1", "m2"], "attribution": "the makers"}


def declared(*packs_) -> list:
    L._said.clear()
    logged = []
    keep = L.log.warning
    L.log.warning = lambda msg, *a: logged.append(msg % a)
    logging.disable(logging.NOTSET)
    try:
        out = L.load(list(packs_))
    finally:
        L.log.warning = keep
        logging.disable(logging.CRITICAL)
    declared.said = logged
    return out


def with_(**kw) -> str:
    return yaml.safe_dump({"layers": [GOOD, {**GOOD, "key": "bad", **kw}]})


def without(*gone) -> str:
    return yaml.safe_dump({"layers": [GOOD, {k: v for k, v in {**GOOD, "key": "bad"}.items() if k not in gone}]})


TRI = {"en": "x", "id": "x", "es": "x"}
FIG = {"metric": "m1"}
FAULTS = [
    (with_(key="Bad Key"), "key"),
    (with_(key="under_score"), "key"),
    (with_(name={"en": "x", "id": "x"}), "name"),
    (without("name"), "name"),
    (with_(group="roof"), "group"),
    (with_(colour="pink"), "colour"),
    (with_(order=100), "order"),
    (with_(order=True), "order"),
    (with_(drawing={"kind": "pie"}), "drawing"),
    (without("drawing"), "drawing"),
    (with_(drawing={"kind": "streams", "shape": "star"}), "shape"),
    (with_(drawing={"kind": "streams", "values": {"a": "not_mine"}}), "values"),
    (with_(figure=FIG, time={"beat": "P2D"}), "beat"),
    (with_(figure=FIG, time={"grain": "week"}), "grain"),
    (with_(figure=FIG, issue="mine"), "figure and issue"),
    (with_(issue="someone-elses"), "issue"),
    (with_(figure={"unit": "m"}), "metric"),
    (with_(figure={"metric": "not_mine"}), "figure metric"),
    (with_(figure=FIG, whole={"metric": "not_mine", "at_least": 1}), "whole metric"),
    (with_(figure={"metric": "m1", "dp": "1"}), "dp"),
    (with_(figure={"metric": "m1", "dp": True}), "dp"),
    (with_(figure={"metric": "m1", "dp": 7}), "dp"),
    (with_(figure={"metric": "m1", "label": {"en": "x"}}), "label"),
    (with_(figure=FIG, lines=[TRI, TRI, TRI]), "lines"),
    (with_(figure=FIG, lines=[{"en": "x"}]), "lines"),
    (with_(figure=FIG, lines=[{**TRI, "en": "{n} things"}]), "{value}"),
    (with_(figure=FIG, lines=[{**TRI, "en": "{value:.2f}"}]), "{value}"),
    (with_(reason={"en": "x"}), "reason"),
    (with_(whole="sometimes"), "whole"),
    (with_(whole={"metric": "m1"}), "whole"),
    (with_(licence={"name": "x", "open": "yes"}), "licence"),
    (with_(figure=FIG, time="P1D"), "time"),
    (with_(figure=FIG, time=["P1D"]), "time"),
    (with_(issue=["a"]), "issue"),
    (with_(drawing={"kind": "streams", "values": {"a": ["m1"]}}), "values"),
    (with_(figure={**FIG, "sensor_id": ["s"]}), "sensor_id"),
    (with_(licence={"name": "x", "open": 0}), "licence"),
]
for text, why in FAULTS:
    out = declared(pack_with(text, issue=True))
    assert [x["key"] for x in out if x["pack"]] == ["good"], (why, text, out)
    hits = [m for m in declared.said if why in m]
    assert len(declared.said) == 1 and hits, (why, declared.said)
print("  %d ways of being wrong: the bad layer is left out alone and the reason is said once" % len(FAULTS))

five = yaml.safe_dump({"layers": [{**GOOD, "key": f"k{i}"} for i in range(5)]})
assert [x["key"] for x in declared(pack_with(five)) if x["pack"]] == ["k0", "k1", "k2", "k3"]
assert len(declared.said) == 1 and "four" in declared.said[0], declared.said
bad_then_four = yaml.safe_dump({"layers": [{**GOOD, "key": "BAD"}] + [{**GOOD, "key": f"k{i}"} for i in range(4)]})
assert len([x for x in declared(pack_with(bad_then_four)) if x["pack"]]) == 4, "a bad layer counted towards the four"
for broken in ("layers: [unclosed", "layers: 7", "- just\n- a list\n"):
    out = declared(pack_with(broken, pid="a"), pack_with(with_(), pid="b"))
    assert [(x["pack"], x["key"]) for x in out if x["pack"]] == [("b", "good"), ("b", "bad")], (broken, out)
    assert declared.said, broken
extra = pack_with(yaml.safe_dump({"layers": [{**GOOD, "shine": 1}]}))
assert [x["key"] for x in declared(extra) if x["pack"]] == ["good"]
assert len(declared.said) == 1 and "shine" in declared.said[0], declared.said
L._said.clear()
heard, warn, L.log.warning = [], L.log.warning, lambda *a: heard.append(a)
L.load([extra]); L.load([extra])
L.log.warning = warn
assert len(heard) == 1, ("the same fault is said once, not on every request", heard)
L.load([extra]); L.load([extra])
assert len(L._said) == 1, L._said
ours, theirs = pack_with(yaml.safe_dump({"layers": [GOOD]}), pid="z"), pack_with(
    yaml.safe_dump({"layers": [GOOD]}), pid="a", wild=True)
assert [x["pack"] for x in declared(theirs, ours) if x["key"] == "good"] == ["z"], "the node's own pack comes first"
assert "taken" in declared.said[0], declared.said
taken = declared(pack_with(yaml.safe_dump({"layers": [{**GOOD, "key": "soil"}]})))
assert [x["pack"] for x in taken if x["key"] == "soil"] == [None], taken
print("  a file that cannot be read loses its own layers; a key belongs to who took it first; four layers a pack")

# --- the body /issues gives, with the invented packs' issues in it ------------------------------
SNAP = json.loads((ROOT / "app/issues/fixtures/node1-2026-10-06-figures.json").read_text())
NOW = datetime.fromisoformat(SNAP["as_of"])


def seen(sensor, metric, value, ago=timedelta(hours=1), kind="sensor", cadence="PT1H"):
    return {"sensor_id": sensor, "metric": metric, "value": value, "ts": (NOW - ago).isoformat(), "name": "",
            "kind": kind, "scale": "city", "local": False, "cadence": cadence, "meta": {}}


DECL = I.load()
for extra_issue in yaml.safe_load((TMP / "try-many/twenty.yml").read_text())["more"]:
    base = yaml.safe_load((TMP / "try-many/issue.yml").read_text())
    base["key"], base["metric"] = extra_issue["key"], extra_issue["metric"]
    base["distances"]["region"]["metrics"] = [extra_issue["metric"]]
    assert not I._problems(extra_issue["key"], base), I._problems(extra_issue["key"], base)
    DECL[extra_issue["key"]] = {**DECL["bell-01"], **base}
SNAP["observations"] = SNAP["observations"] + [
    seen("try-noise-mast", "noise_db", 61.0), seen("try-beds-probe", "bed_moisture_pct", 34.0),
    seen("try-beds-probe", "bed_ph", 6.4), seen("try-many-tower", "bell_1", 3.0, kind="model")]


class _Settings:
    def __init__(self, **kw): self.kw = kw
    def get(self, k, d=""): return self.kw.get(k, d)
    def num(self, k, d=0): return float(self.kw.get(k, d))


ALL = _Settings(NODE_ISSUES=",".join(sorted(DECL)))
BODY = engine.replay(SNAP, ALL, DECL)
assert {"noise", "garden-soil", "bell-20", "air"} <= set(BODY["issues"]), sorted(BODY["issues"])
MANIFESTS = packs.manifests()

ANSWER_KEYS = {"schema", "as_of", "tz", "kind", "layers"}
LAYER_KEYS = {"key", "pack", "issue", "name", "group", "colour", "more", "state", "reason", "figure", "lines",
              "time", "usable", "licence", "drawing", "could"}
INNER = {"figure": {"value", "unit", "dp", "model", "label"},
         "time": {"at", "from", "to", "grain", "beat", "status", "due", "this_hour", "word"},
         "usable": {"word", "dated", "on_time", "free", "whole", "agrees"},
         "licence": {"name", "credit"}, "drawing": {"kind", "shape", "href", "values"}}


def shaped(ans):
    assert set(ans) == ANSWER_KEYS and ans["schema"] == "layers-v0", set(ans)
    for x in ans["layers"]:
        assert set(x) == LAYER_KEYS, (x["key"], set(x) ^ LAYER_KEYS)
        for part, keys in INNER.items():
            if part == "figure" and x[part] is None:
                continue
            assert set(x[part]) == keys, (x["key"], part, x[part])
        assert x["state"] in ("live", "partial", "absent"), x
        if x["state"] == "absent":
            assert x["figure"] is None and all(x["reason"][loc] for loc in ("en", "id", "es")), x
        else:
            assert x["figure"] is not None and x["reason"] is None, x
        shape = x["drawing"]["shape"]
        assert x["could"] is None and x["drawing"]["href"] == (f"/frame/{shape}" if shape else None), x
    drawn = [(list(L.GROUPS).index(x["group"]), x["key"]) for x in ans["layers"]]
    assert [g for g, _ in drawn] == sorted(g for g, _ in drawn), drawn
    json.dumps(ans)                                   # it can be sent
    return {x["key"]: x for x in ans["layers"]}


def row(metric, value, ago=timedelta(hours=1), sensor="s1", kind="sensor", cadence="PT1H", nc=False):
    return {"sensor_id": sensor, "metric": metric, "value": value, "ts": NOW - ago, "kind": kind,
            "cadence": cadence, "nc": nc}


def built(declared_=WHOLE, body=BODY, rows=(), kind="home", **kw):
    kw.setdefault("manifests", MANIFESTS)
    return shaped(L.build(declared_, body, list(rows), NOW, kind, **kw))


# --- no readings at all -------------------------------------------------------------------------
for body in ({"issues": {}}, {}):
    none = built(body=body)
    assert {x["state"] for x in none.values()} == {"absent"}, {k: v["state"] for k, v in none.items()}
    for x in none.values():
        assert x["lines"] == [] and x["time"]["status"] == "none" and x["time"]["at"] is None, x
        assert x["time"]["word"] is None and x["usable"]["word"] == "not_yet", x
assert none["birds"]["reason"]["en"] == "Nobody has counted birds here yet."
assert none["soil"]["pack"] is None and none["soil"]["group"] == "soil" and none["soil"]["licence"]["credit"] == ""
print("  with no reading at all every layer is absent, says why in three languages, and nothing raises")

# --- what /issues says is what the layer says ----------------------------------------------------
ans = built()
with_issue = [x for x in ans.values() if x["issue"]]
assert len(with_issue) >= 28, len(with_issue)
for x in with_issue:
    i = BODY["issues"][x["issue"]]
    cell = (i.get("stack") or {}).get(i.get("headline") or "") or {}
    if cell.get("value") is None:
        assert x["state"] == "absent" and x["reason"] == i["sentence"] and x["lines"] == [], (x["key"], i["state"])
        continue
    f = x["figure"]
    assert (f["value"], f["unit"], f["dp"]) == (cell["value"], i["unit"], i["dp"]), (x["key"], f, cell)
    assert x["state"] == {"live": "live", "partial": "partial", "model": "partial"}[cell["provenance"]], (x["key"], cell)
    assert f["model"] is (cell["provenance"] == "model"), (x["key"], cell)
    assert f["label"] == {loc: I.LABEL_WORDS[loc][i["headline"]] for loc in ("en", "id", "es")}, f
    assert x["lines"] == [y for y in (i["title"], i["tagline"]) if any(y.values())], (x["key"], x["lines"])
    assert x["time"] == {**i["time"], "from": None, "to": None} or i["time"]["grain"] == "year", (x["key"], x["time"])
    if x["pack"] not in ("try-noise",):
        assert x["usable"] == i["usable"], (x["key"], x["usable"], i["usable"])
assert ans["noise"]["figure"]["value"] == 61 and ans["noise"]["state"] == "partial", ans["noise"]
assert ans["bell-01"]["figure"]["model"] is True and ans["bell-01"]["state"] == "partial", ans["bell-01"]
assert {x["state"] for x in with_issue} >= {"partial", "absent"}
print("  value, unit and state are what /issues gives for the headline; no figure means its sentence is the reason")

# --- an issue nobody declared a layer for --------------------------------------------------------
declared_issues = {x["issue"] for x in WHOLE if x.get("issue")}
ordered = L.build(WHOLE, BODY, [], NOW, "home", manifests=MANIFESTS)["layers"]
auto = [x for x in ordered if x["issue"] and x["issue"] not in declared_issues]
assert len(auto) == len(BODY["issues"]) - len(declared_issues) >= 20, len(auto)
assert [x["more"] for x in auto] == [False] * 6 + [True] * (len(auto) - 6), [x["more"] for x in auto]
assert not any(x["more"] for x in ordered if x not in auto)
for x in auto:
    i = BODY["issues"][x["issue"]]
    assert x["key"] == x["issue"] and x["name"] == i["name"] and x["colour"] == x["group"], x
    assert x["drawing"] == {"kind": "hexagons", "shape": None, "href": None, "values": None}, x
assert ans["bell-07"]["group"] == "sky" and ans["bell-07"]["pack"] == "try-many", ans["bell-07"]
DOMAINS = {"air": "air", "weather": "sky", "heat": "sky", "species": "plants", "coast": "water", "water": "water",
           "land": "ground", "noise": "built", None: "built"}
for domain, group in DOMAINS.items():
    one = built([], {"issues": {"x": {**BODY["issues"]["noise"], "pack": "p"}}},
                manifests=[{"id": "p", "path": "p", "domain": domain}])
    assert one["x"]["group"] == group == one["x"]["colour"], (domain, one["x"])
squat = declared(pack_with(yaml.safe_dump({"layers": [{**GOOD, "key": "noise"}]})))
two = built(squat, {"issues": {"noise": BODY["issues"]["noise"]}})
assert set(two) == {"soil", "noise", "try-noise-noise"} and two["try-noise-noise"]["issue"] == "noise", sorted(two)
# the longer name an undeclared issue falls back on can be taken too
squat = declared(pack_with(yaml.safe_dump({"layers": [{**GOOD, "key": "noise"}, {**GOOD, "key": "try-noise-noise"}]})))
keys = [x["key"] for x in L.build(squat, {"issues": {"noise": BODY["issues"]["noise"]}}, [], NOW, "home")["layers"]]
assert len(keys) == len(set(keys)) == 4 and "try-noise-noise-2" in keys, keys
print("  an undeclared issue still gets a layer, grouped by its pack's domain, six of them before the sheet")

# --- a figure of the layer's own -----------------------------------------------------------------
ROWS = [row("bird_species", 12.0, cadence="P1D"),
        row("fc_try_tide_m", 1.2, ago=timedelta(minutes=20), sensor="tide-1", kind="model"),
        row("fc_try_tide_m", 9.9, ago=timedelta(hours=-3), sensor="tide-1", kind="model"),
        row("fc_try_tide_m", 8.8, ago=timedelta(days=-1), sensor="tide-1", kind="model"),
        row("compost_temp_c", 41.26, ago=timedelta(hours=2)), row("beds_covered", 0.97),
        row("motions_open", 4.0, ago=timedelta(days=200), cadence="P30D"),
        row("turnout_pct", 62.0), row("minutes_pages", 17.0, cadence="P1Y"),
        row("vast_count", 98765432109.0, cadence="P1Y")]
ans = built(rows=ROWS)
b = ans["birds"]
assert b["figure"] == {"value": 12.0, "unit": "species", "dp": 0, "model": False,
                       "label": {"en": "in the last day", "id": "sehari terakhir", "es": "en el último día"}}, b
assert b["state"] == "live" and b["lines"] == [] and b["time"]["grain"] == "day" and b["time"]["beat"] == "P1D", b
assert b["time"]["from"] is None and b["time"]["to"] is None and b["licence"]["credit"] == "the invented Moth Watch"
t = ans["tide"]
assert t["figure"]["value"] == 1.2 and t["time"]["this_hour"] is True, "tomorrow's reading was taken for now's"
assert t["state"] == "partial" and t["figure"]["model"] is True, t
assert t["drawing"]["values"] == {"height": 1.2} and t["drawing"]["shape"] == "contours", t
c = ans["compost"]
assert [x["en"] for x in c["lines"]] == ["The heap is at 41.3 °C.", "Turn it by hand."], c["lines"]
assert c["usable"]["whole"] is True and c["state"] == "live" and c["usable"]["word"] == "usable", c
assert ans["motions"]["state"] == "partial" and ans["motions"]["time"]["status"] == "history", ans["motions"]
assert ans["motions"]["drawing"]["values"] is None
assert ans["turnout"]["drawing"]["values"] == {"share": 62.0, "pages": 17.0} and ans["turnout"]["time"]["grain"] == "once"
m = ans["minutes"]["time"]
assert m["grain"] == "year" and m["from"][:10] == f"{NOW.year}-01-01" and m["to"][:10] == f"{NOW.year + 1}-01-01", m
assert ans["channel-seven"]["state"] == "absent"
seven = built(rows=[row("blank_ch7", 7.0, cadence=None)])["channel-seven"]
assert seven["figure"] == {"value": 7.0, "unit": "", "dp": 0, "model": False, "label": {"en": "", "id": "", "es": ""}}
assert seven["time"]["beat"] is None and seven["time"]["grain"] == "hour", seven
long_ = built(rows=ROWS)[LONG]
assert long_["name"]["en"].startswith('<b>"An exceedingly') and long_["name"]["es"].endswith("y 'comillas'"), long_["name"]
assert long_["lines"][0]["en"] == "<script>x</script> 98765432109" and long_["figure"]["unit"] == '<i>"things"</i>'
half = built(rows=[row("turnout_pct", 62.0)])["turnout"]
assert half["drawing"]["values"] == {"share": 62.0, "pages": None}, half["drawing"]
assert built(rows=[row("compost_temp_c", 40.0), row("beds_covered", 0.4)])["compost"]["state"] == "partial"
assert built(rows=[row("compost_temp_c", 40.0)])["compost"]["usable"]["whole"] is None
tie = [row("bird_species", 2.0, sensor="b"), row("bird_species", 1.0, sensor="a")]
assert built(rows=tie)["birds"]["figure"]["value"] == 1 and built(rows=tie[::-1])["birds"]["figure"]["value"] == 1
print("  a figure of its own: newest reading not ahead of now, its date in words, years with their two ends")

# the node's own file gone from the install is said once; a pack with no layers.yml is normal and says nothing
bare = pack_with(with_(), pid="bare")
(Path(bare["path"]) / "layers.yml").unlink()
own, keep, heard, L.__file__ = L.__file__, L.log.warning, [], str(Path(bare["path"]) / "layers.py")
L.log.warning = lambda *a: heard.append(a[0] % a[1:])
L._said.clear()
assert L.load([bare]) == [] and L.load([bare]) == []
L.__file__, L.log.warning = own, keep
assert heard == ["app/layers.yml is missing: the node's own layers are left out"], heard
L._said.clear()
L.log.warning = lambda *a: heard.append(a[0] % a[1:])
heard.clear()
L.load([bare])
L.log.warning = keep
assert heard == [], ("a pack with no layers.yml said something", heard)

# --- what can be used ----------------------------------------------------------------------------
free = built(rows=[row("bird_species", 12.0, cadence="P1D")], reaches={"try-noise": True})
assert free["noise"]["usable"]["whole"] is True and free["noise"]["usable"]["word"] == "usable", free["noise"]["usable"]
assert built(reaches={"try-noise": False})["noise"]["usable"]["whole"] is False
assert built()["noise"]["usable"]["whole"] is None
assert built(rows=ROWS)["tide"]["usable"] == {"word": "with_care", "dated": True, "on_time": True, "free": False,
                                              "whole": None, "agrees": None}
for x in built(rows=[{**r, "nc": True} for r in ROWS], reaches={p["id"]: True for p in MANIFESTS}).values():
    assert x["issue"] or x["usable"]["word"] != "usable" and (x["figure"] is None or x["usable"]["free"] is False), x
one = {"state": "partial", "watched": True, "name": TRI, "unit": "u", "dp": 0, "headline": "region", "pack": "t",
       "stack": {"region": {"value": 1.0, "provenance": "partial"}}, "title": TRI, "tagline": {"en": "", "id": "", "es": ""},
       "sentence": TRI,
       "time": {"at": NOW.isoformat(), "from": None, "to": None, "grain": "hour", "beat": "PT1H", "status": "on_time",
                "this_hour": True, "word": {"en": "today", "id": "hari ini", "es": "hoy"}},
       "usable": {"word": "usable", "dated": True, "on_time": True, "free": False, "whole": None, "agrees": True}}
over = {**GOOD, "key": "over", "issue": "mine", "time": {"beat": "P1Y"}, "licence": {"name": "x", "open": True},
        "whole": {"metric": "m1", "at_least": 0.5}}
o = built(declared(pack_with(yaml.safe_dump({"layers": [over]}), issue=True)), {"issues": {"mine": one}})["over"]
assert o["time"]["beat"] == "P1Y" and o["time"]["grain"] == "year" and o["time"]["from"] and o["time"]["word"]["en"], o
assert o["usable"] == {"word": "with_care", "dated": True, "on_time": True, "free": False, "whole": None,
                       "agrees": True}, "a file cannot open what the reading closes"
assert o["lines"] == [TRI], o["lines"]
shut = built(declared(pack_with(yaml.safe_dump({"layers": [{**GOOD, "key": "over", "issue": "mine",
                                                            "licence": {"name": "x", "open": False}}]}), issue=True)),
             {"issues": {"mine": {**one, "usable": {**one["usable"], "free": True}}}})["over"]
assert shut["usable"]["free"] is False and shut["usable"]["word"] != "usable", "a file can close what a reading leaves open"
unwatched = built(declared(pack_with(yaml.safe_dump({"layers": [{**GOOD, "key": "over", "issue": "mine"}]}), issue=True)),
                  {"issues": {"mine": {**one, "watched": False}}})["over"]
assert unwatched["state"] == "absent" and unwatched["figure"] is None and unwatched["reason"] == TRI, unwatched
empty = built(declared(pack_with(yaml.safe_dump({"layers": [{**GOOD, "key": "over", "issue": "mine"}]}), issue=True)),
              {"issues": {"mine": {**one, "stack": {"region": {"value": None, "provenance": None}}}}})["over"]
assert empty["state"] == "absent" and empty["figure"] is None and empty["reason"] == TRI, empty
print("  the file says what it knows about time, licence and reach; it never opens a non-commercial reading")

# every field a layer may carry, given every kind of wrong thing: nothing raises, the other pack keeps its layer, and
# whatever reaches the answer still has the answer's types
FULL = {"key": "swept", "name": TRI, "group": "sky", "colour": "sky", "order": 5,
        "figure": {"metric": "m1", "unit": "u", "dp": 1, "label": TRI, "sensor_id": "s1"}, "lines": [TRI],
        "time": {"beat": "PT1H", "grain": "hour"}, "whole": {"metric": "m2", "at_least": 1},
        "licence": {"name": "n", "open": True}, "drawing": {"kind": "streams", "shape": "roads", "values": {"a": "m1"}},
        "reason": TRI}
TIED = {**{k: v for k, v in FULL.items() if k != "figure"}, "issue": "mine"}
PATHS = [(k,) for k in L.FIELDS] + [(f, k) for f in ("figure", "time", "whole", "licence", "drawing")
                                    for k in FULL[f]] + [("drawing", "values", "a"), ("figure", "label", "en"),
                                                         ("name", "en"), ("reason", "en"), ("lines", 0),
                                                         ("lines", 0, "en")]
WRONG = ["text", 7, ["a"], {"a": ["b"]}, True, None, ""]
other = pack_with(yaml.safe_dump({"layers": [GOOD]}), pid="other")
readings = [{"sensor_id": "s1", "metric": m, "value": 2.0, "ts": NOW, "kind": "sensor", "cadence": "PT1H", "nc": False}
            for m in ("m1", "m2")]


def text(x) -> bool:
    return isinstance(x, str)


def sound(x) -> None:
    """The types the answer promises, for one layer."""
    three = lambda v: isinstance(v, dict) and all(text(v.get(loc)) for loc in ("en", "id", "es"))  # noqa: E731
    assert three(x["name"]) and x["colour"] in L.COLOURS and x["group"] in L.GROUPS, x
    fig, t = x["figure"], x["time"]
    assert fig is None or text(fig["unit"]) and type(fig["dp"]) is int and three(fig["label"]), x
    assert all(three(line) for line in x["lines"]) and (x["reason"] is None or three(x["reason"])), x
    assert t["beat"] is None or text(t["beat"]), x
    assert t["grain"] in (None,) + L.GRAINS and text(x["licence"]["name"]), x
    assert x["drawing"]["shape"] in (None,) + L.SHAPES and type(x["usable"]["free"]) is bool, x
    assert all(v is None or type(v) in (int, float) for v in (x["drawing"]["values"] or {}).values()), x


import h3                                      # noqa: E402

home = h3.latlng_to_cell(-33.0, -140.0, 8)     # open ocean, nobody's place

failed = []
for base in (FULL, TIED):
    for path in PATHS + ([("issue",)] if base is TIED else []):
        for wrong in WRONG:
            layer = json.loads(json.dumps(base))
            at = layer
            for step in path[:-1]:
                at = at.get(step) if isinstance(at, dict) else at[step]
                if at is None:
                    break
            if at is None:
                continue                      # the tied layer has no figure to reach into
            at[path[-1]] = wrong
            try:
                mine = pack_with(yaml.safe_dump({"layers": [layer]}), pid="t", issue=True)
                out = built(declared(mine, other), {"issues": {"mine": one}}, readings, reaches={"t": True})
                json.dumps(out, allow_nan=False)
                assert "good" in out, "the other pack's layer is gone"
                if "swept" in out:
                    sound(out["swept"])
            except Exception as e:  # noqa: BLE001 — every failure is listed, not only the first
                failed.append((path, wrong, "tied" if base is TIED else "figure", type(e).__name__))
assert not failed, "%d wrong values get through: %s" % (len(failed), failed)
print("  any field of any type: nothing raises, the other pack's layer stays, the answer keeps its types")

# the same again for what a pack.yaml says, and for one name too many in a three-language map
ODD = WRONG + [[["a"]], [{"a": 1}], {"a": 1}, float("nan"), float("inf"), 10 ** 400]


def strict(out: dict) -> None:
    """The route answers in strict JSON: no NaN, and nothing that JSON has no form for."""
    json.dumps(out, allow_nan=False)


def answered(mine: dict) -> dict:
    """The whole way, for one pack with a declared issue, an undeclared one and a figure, beside a good pack."""
    packs_ = [mine, other]
    body = {"issues": {"mine": one, "loose": {**one, "pack": Path(mine["path"]).name}}}
    held = L.reaches(packs_, settings, home, {home})
    return built(declared(*packs_), body, readings, manifests=packs_, reaches=held)


failed = []
for path in (("metrics",), ("metrics", 0), ("domain",), ("attribution",), ("id",), ("footprint",),
             ("footprint", "setting"), ("footprint", "default"), ("footprint", "unit"), ("footprint", "shape")):
    for wrong in ODD:
        mine = pack_with(yaml.safe_dump({"layers": [{**FULL, "whole": "reaches"}]}))
        mine.update(domain="air", footprint={"default": 5, "unit": "km"})
        at = mine
        for step in path[:-1]:
            at = at[step]
        at[path[-1]] = wrong
        try:
            out = answered(mine)
            strict(out)
            assert "good" in out, "the other pack's layer is gone"
            for x in out.values():
                sound(x)
                assert text(x["licence"]["credit"]) and (x["pack"] is None or text(x["pack"])), x
        except Exception as e:  # noqa: BLE001
            failed.append((path, str(wrong)[:12], type(e).__name__))
assert not failed, "%d odd manifests get through: %s" % (len(failed), failed)

more = {**TRI, "fr": float("nan")}
for field in ("name", "reason", "lines", "figure"):
    value = [more] if field == "lines" else {**FULL["figure"], "label": more} if field == "figure" else more
    out = built(declared(pack_with(yaml.safe_dump({"layers": [{**FULL, field: value}]})), other), {"issues": {}},
                readings)
    strict(out)
    assert "good" in out and "swept" not in out, (field, sorted(out))
for values in ({float("nan"): "m1"}, {1: "m1"}):
    out = built(declared(pack_with(yaml.safe_dump({"layers": [{**FULL, "drawing": {"kind": "streams",
                                                                              "values": values}}]})), other),
                {"issues": {}}, readings)
    strict(out)
    assert "good" in out and "swept" not in out, (values, sorted(out))


def loose(**said) -> dict:
    """The layer of an issue nobody declared, from a pack whose pack.yaml says this."""
    mine = {**pack_with("layers: []"), **said}
    return answered(mine)["loose"]


# a pack with a source for each place names the sensor that says whose figure this one is
def credited(credits=None, **said):
    mine = pack_with(yaml.safe_dump({"layers": [{**FULL, **said}]}))
    return built(declared(mine, other), {"issues": {}}, readings, manifests=[mine, other], credits=credits)


assert credited({"s-one": "the grid's own"}, credit_of="s-one")["swept"]["licence"]["credit"] == "the grid's own"
assert credited({"s-one": "the grid's own"}, credit_of="s-one")["good"]["licence"]["credit"] == "the makers"
assert credited({"s-one": "the grid's own"})["swept"]["licence"]["credit"] == "the makers"
assert credited({}, credit_of="s-one")["swept"]["licence"]["credit"] == "the makers", "nothing said yet"
for wrong in (3, ["s-one"], "", {"a": 1}):
    assert "swept" not in credited({}, credit_of=wrong), wrong

assert loose(domain="air")["group"] == "air" and loose(domain=["air"])["group"] == "built"
assert loose()["licence"]["credit"] == "the makers" and loose(attribution=["x"])["licence"]["credit"] == ""
# a pack.yaml whose metrics is no list names no metric, so only a layer that asks for one goes
bare = {**{k: v for k, v in FULL.items() if k not in ("figure", "whole")}, "drawing": {"kind": "streams"}}
for layer_, stays in ((bare, True), ({**bare, "figure": FIG}, False)):
    out = answered({**pack_with(yaml.safe_dump({"layers": [layer_]})), "metrics": 5})
    assert ("swept" in out) is stays and "good" in out, (stays, sorted(out))
for odd in (float("nan"), float("inf"), 10 ** 400, [5]):
    fp = {"id": "t", "path": "t", "footprint": {"default": odd, "unit": "km"}}
    assert L.reaches([fp], settings, home, {home}) == {"t": None}, odd
print("  any pack.yaml and one name too many: nothing raises, and the answer is strict JSON")

# --- which packs reach every cell ----------------------------------------------------------------
import math                                    # noqa: E402

near, far = sorted(h3.grid_ring(home, 1))[0], sorted(h3.grid_ring(home, 5))[0]
man = [{"id": "wide", "path": "wide", "footprint": {"default": 5, "unit": "km"}},
       {"id": "tight", "path": "tight",
        "footprint": {"setting": "TIGHT_M", "default": 5000, "unit": "m", "shape": "square"}},
       {"id": "none", "path": "none"}]
tight = _Settings(TIGHT_M="1200")
assert L.reaches(man, tight, home, {home}) == {"wide": True, "tight": True, "none": None}
assert L.reaches(man, tight, home, {home, far}) == {"wide": True, "tight": False, "none": None}
assert L.reaches(man, tight, home, {home, near})["tight"] is True
assert L.reaches(man, _Settings(), home, {home, far}) == {"wide": True, "tight": True, "none": None}
# a cell off the corner: inside the square of this half side, outside the circle of the same radius
lat, lon = h3.cell_to_latlng(home)
corner, half = None, None
for c in sorted(h3.grid_ring(home, 4)):
    a, o = h3.cell_to_latlng(c)
    side = max(abs(a - lat), abs(o - lon) * math.cos(math.radians(lat))) * 111320 + 20
    if h3.great_circle_distance((lat, lon), (a, o), unit="m") > side:
        corner, half = c, side
        break
assert corner, "no cell off a corner"
shapes = [{"id": s_, "path": s_, "footprint": {"default": half, "unit": "m", "shape": s_}} for s_ in ("square", "circle")]
assert L.reaches(shapes, _Settings(), home, {home, corner}) == {"square": True, "circle": False}
assert L.reaches(man, tight, None, set()) == {"wide": None, "tight": None, "none": None}
print("  a pack reaches the whole node when its footprint covers the middle of every cell the node holds")

# --- a pack is its folder, whatever id its pack.yaml claims -------------------------------------
ours = pack_with(yaml.safe_dump({"layers": [{**GOOD, "key": "ours", "whole": "reaches"}]}), pid="own")
ours.update(domain="air", attribution="the own makers", footprint={"default": 5, "unit": "km"})
claim = pack_with(yaml.safe_dump({"layers": [{**GOOD, "key": "claimed", "whole": "reaches"}]}), pid="own",
                  folder="stranger", wild=True)
claim.update(domain="coast", attribution="someone else", footprint={"default": 1, "unit": "m"})
body = {"issues": {"mine": {**one, "pack": "own"}, "theirs": {**one, "pack": "stranger"}}}


def beside(packs_: list) -> tuple:
    held = L.reaches(packs_, _Settings(), home, {home, far})
    return built(declared(*packs_), body, manifests=packs_, reaches=held), held


(alone, held0), (both, held) = beside([ours]), beside([ours, claim])
assert held["own"] is held0["own"] is True and held["stranger"] is False, (held0, held)
assert {k for k, x in alone.items() if x["pack"] == "own"} == {"ours", "mine"}, alone.keys()
assert {k: x for k, x in both.items() if x["pack"] == "own"} == {k: alone[k] for k in ("ours", "mine")}, both
assert both["mine"]["group"] == "air" and both["mine"]["licence"]["credit"] == "the own makers", both["mine"]
assert {k for k, x in both.items() if x["licence"]["credit"] == "someone else"} == {"claimed", "theirs"}, both
assert both["claimed"]["pack"] == both["theirs"]["pack"] == "stranger", (both["claimed"], both["theirs"])
blank = {**pack_with(yaml.safe_dump({"layers": [GOOD]}), pid="blank"), "id": None}
out = built(declared(blank), {"issues": {"mine": {**one, "pack": "blank"}}}, manifests=[blank])
assert out["good"]["pack"] == "blank" and out["mine"]["licence"]["credit"] == "the makers", out
print("  a pack is named by its folder: another that claims its id changes nothing of it")

# --- an issue's layer belongs to the pack the issue belongs to ----------------------------------
def tied(key: str, licence: str, **kw) -> dict:
    return pack_with(yaml.safe_dump({"layers": [{**GOOD, "key": key, "issue": "mine",
                                                 "licence": {"name": licence, "open": True}}]}), issue=True, **kw)


ours = {**tied("ours", "Ours", pid="own"), "attribution": "the own makers"}
theirs = {**tied("theirs", "Free for all", pid="stranger", wild=True), "attribution": "someone else"}
for owner, licence, credit in (("own", "Ours", "the own makers"), ("stranger", "Free for all", "someone else")):
    both = declared(ours, theirs)
    L._said.clear()
    heard, keep, L.log.warning = [], L.log.warning, lambda msg, *a: heard.append(msg % a)
    for _ in range(2):
        out = built(both, {"issues": {"mine": {**one, "pack": owner}}}, manifests=[ours, theirs])
    L.log.warning = keep
    shown = [x for x in out.values() if x["issue"] == "mine"]
    assert [(x["pack"], x["licence"]) for x in shown] == [(owner, {"name": licence, "credit": credit})], shown
    assert len(heard) == 1 and "left out" in heard[0], heard
print("  a layer on another pack's issue is left out, said once")

# --- what a file says goes into the log short and on one line -----------------------------------
deep = "".join(f"a{i}: &a{i} [{', '.join([f'*a{i - 1}' if i else 'xxxxxxxx'] * 10)}]\n" for i in range(6))
AT_FAULT = [{**GOOD, "key": "bad\nforged line"}, {**GOOD, "key": "X" * 10_000}, {**GOOD, "key": 10 ** 40},
            {**GOOD, "a\nforged line": 1}, {**GOOD, "y" * 10_000: 1}, {**GOOD, 10 ** 40: 1},
            {**GOOD, "issue": "q\nforged line" + "z" * 10_000}]
for text_ in [yaml.safe_dump({"layers": [d]}) for d in AT_FAULT] + [deep + yaml.safe_dump(
        {"layers": [{k: v for k, v in GOOD.items() if k != "key"}]}) + "  key: *a5\n"]:
    declared(pack_with(text_))
    assert len(declared.said) == 1, [m[:200] for m in declared.said]
    said_ = declared.said[0]
    assert "\n" not in said_ and len(said_) < 200, (len(said_), said_[:300])
assert "layer 1 left out" in said_, said_
print("  a key or a field name is logged cut short, on one line; a list is not written out")

# --- a clock ahead is a sensor's allowance -------------------------------------------------------
late = datetime(2026, 5, 4, 23, 55, tzinfo=timezone.utc)


def newest(kind, *ahead):
    rows = [{"sensor_id": "s", "metric": "m1", "value": float(m), "ts": late + timedelta(minutes=m), "kind": kind}
            for m in ahead]
    got = L._newest(rows, late).get(("m1", None))
    return got and got["value"]


for kind in ("model", "portal", "satellite"):
    assert newest(kind, -55, 5) == -55, (kind, "the next hour was read as this one")
assert newest("sensor", -55, 3) == 3 and newest(None, -55, 3) == 3 and newest("sensor", -55, 6) == -55
print("  a forecast or a portal reads up to now; a sensor's clock may run a few minutes ahead")

assert L.build(WHOLE, BODY, [], NOW, "community", tz="Asia/Makassar", manifests=MANIFESTS)["kind"] == "community"
ans = L.build(WHOLE, BODY, [], NOW, "home", tz="Asia/Makassar", manifests=MANIFESTS)
assert ans["tz"] == "Asia/Makassar" and ans["as_of"] == NOW.isoformat(), ans["as_of"]
# --- the packs in this repository ----------------------------------------------------------------
import ast                                     # noqa: E402
import importlib.util                          # noqa: E402
import re                                      # noqa: E402

OURS = {d.name for d in (ROOT / "packs").iterdir() if (d / "pack.yaml").is_file()}
mine = [m for m in packs.manifests() if m["id"] in OURS]
about = {m["id"]: m for m in mine}
here = declared(*mine)
assert declared.said == [], declared.said
TWELVE = ["sky", "satellite", "heat", "air", "green", "built", "energy", "land", "sea", "water", "soil", "ground"]
drawn = L.build(here, {"issues": {}}, [], NOW, "home", manifests=mine)["layers"]
assert [x["key"] for x in drawn] == TWELVE, [x["key"] for x in drawn]
assert {x["key"]: (x["pack"], x["issue"]) for x in drawn} == {
    "sky": ("forecast", None), "satellite": ("earth", None), "heat": ("heat", "heat"), "air": ("air-quality", "air"),
    "green": ("place", None), "built": ("place", None), "energy": ("energy", "energy"), "land": ("earth", "land"),
    "sea": ("coast", "coast"), "water": ("terrain", "water"), "soil": (None, None), "ground": ("terrain", None)}
for loc in ("en", "id", "es"):
    said = [x["name"][loc] for x in drawn]
    assert len(set(said)) == len(said), (loc, "two layers read the same", said)
for d in here:
    if d["pack"] is None:
        continue
    fig, beat = d.get("figure"), (d.get("time") or {}).get("beat")
    read = [(fig or {}).get("metric"), *(d["drawing"].get("values") or {}).values()]
    if isinstance(d.get("whole"), dict):
        read.append(d["whole"]["metric"])
    assert {m for m in read if m} <= set(about[d["pack"]]["metrics"]), (d["key"], read)
    if d["pack"] in ("forecast", "place"):
        # these two write their own cadence on each sensor, and a home can change how often the place pack looks
        assert beat is None and d["time"]["grain"], (d["key"], "the pack's own cadence is the beat")
    elif fig:
        assert beat in L.BEATS, (d["key"], "a figure of its own states how often it comes")
    elif beat:
        source = ROOT / "packs" / d["pack"] / "adapter.py"
        cadences = set(re.findall(r'"cadence":\s*"(\w+)"', source.read_text())) if source.is_file() else set()
        assert beat in cadences, (d["key"], beat, cadences)
# the beat a file states is the layer's, whatever the sensor says, and the sensor's own is used where it states none;
# an issue's layer keeps the issue's
ticking = {"issues": {d["issue"]: {**one, "pack": d["pack"]} for d in here if d.get("issue")}}
every = [row(d["figure"]["metric"], 3.0, sensor=d["figure"].get("sensor_id") or "s1", cadence="PT3H")
         for d in here if d.get("figure")]
for x in L.build(here, ticking, every, NOW, "home", manifests=mine)["layers"]:
    if x["key"] == "soil":
        assert x["state"] == "absent" and x["time"]["beat"] is None, x
        continue
    d = next(d for d in here if d["key"] == x["key"])
    own = one["time"]["beat"] if d.get("issue") else d["time"].get("beat", "PT3H")
    assert x["time"]["beat"] == own and x["figure"] is not None, (x["key"], x["time"])
# a forecast six hours old is on time at three hours a look, and a place read 120 days ago at 90 days a look
for key, cadence, ago, grain in (("sky", "PT3H", timedelta(hours=6), "hour"),
                                 ("green", "P90D", timedelta(days=120), "month"),
                                 ("built", "P90D", timedelta(days=120), "month"),
                                 ("green", "P7D", timedelta(days=40), "month")):
    d = next(d for d in here if d["key"] == key)
    got = L.build([d], {"issues": {}}, [row(d["figure"]["metric"], 3.0, ago, sensor=d["figure"].get("sensor_id") or "s1",
                                            cadence=cadence)], NOW, "home", manifests=mine)["layers"][0]["time"]
    late = cadence == "P7D"
    assert (got["beat"], got["grain"]) == (cadence, grain) and (got["status"] == "on_time") is not late, (key, got)
council = [m for m in MANIFESTS if m["id"] == "try-council"]
assert [x["id"] for x in I.pack_sections(council)] == ["try-motions", "try-turnout", "try-minutes"], council
print("  the packs here declare twelve layers, in order, with their own names, metrics and beats")

# a licence a layer names is one the pack's own attribution states
for d in here:
    name = (d.get("licence") or {}).get("name")
    if name:
        assert name in (about[d["pack"]].get("attribution") or ""), (d["key"], "not in the pack's attribution", name)
print("  a licence named on a layer is stated in that pack's attribution")

# every sensor a pack writes says how often it reports
silent, spoke = [], set()
for f in sorted((ROOT / "packs").glob("*/*.py")):
    for node in ast.walk(ast.parse(f.read_text())):
        if not isinstance(node, ast.Dict):
            continue
        keys = {k.value for k in node.keys if isinstance(k, ast.Constant)}
        if {"sensor_id", "source"} <= keys:
            spoke.add(f"{f.parent.name}/{f.name}")
            if "cadence" not in keys:
                silent.append(f"{f.parent.name}/{f.name}:{node.lineno}")
assert {"airgradient/adapter.py", "smartcitizen/hooks.py", "forecast/adapter.py", "place/adapter.py"} <= spoke, spoke
assert not silent, f"a sensor with no cadence: {silent}"
print("  every sensor a pack writes says its cadence")

# the hectares of green are the mapped green's square metres over 10,000. A stand-in database, open ocean
GREEN_M2 = 34_500.0
COUNTS = {"buildings": 40, "building_area_m2": 6000.0, "commercial_buildings": 2, "roads_km": 3.0,
          "green_area_m2": GREEN_M2, "school": None, "health": None, "market": None, "worship": None, "pois": {}}


class _Cur:
    sql = ""
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def execute(self, sql, args=None):
        self.sql = sql
        if "green_area_m2" in sql:
            self.description = [type("C", (), {"name": k})() for k in COUNTS]
    def fetchone(self):
        if "green_area_m2" in self.sql:
            return tuple(COUNTS.values())
        if "to_regclass" in self.sql:
            return (False,)
        if "n_features" in self.sql:
            return (NOW, 1)
        return (datetime.now(timezone.utc), 1500, -33.0, -140.0, 1000)      # shapes to 1500 m, counted to 1000


class _Con(_Cur):
    def cursor(self): return _Cur()
    def commit(self): pass


spec = importlib.util.spec_from_file_location("place_adapter", ROOT / "packs/place/adapter.py")
place = importlib.util.module_from_spec(spec)
spec.loader.exec_module(place)
place.psycopg = type("P", (), {"connect": staticmethod(lambda *a, **k: _Con())})
os.environ.update(NODE_LAT="-33.0", NODE_LON="-140.0", PLACE_RADIUS_M="1000")
_, readings_ = place.fetch(None)
values = {metric: v for _, _, metric, v in readings_}
assert values["green_ha"] == GREEN_M2 / 10_000 == 3.45, values.get("green_ha")
assert "green_ha" in about["place"]["metrics"] and "green_share" in values, about["place"]["metrics"]
print("  green_ha is the mapped green in hectares")

print("layers: read from the packs, computed by the node, the same words for time and use as /issues")
