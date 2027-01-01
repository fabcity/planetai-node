"""The issue declarations: they validate, they cover every shipped pack, and a fifth one is one file.

  · the four shipped app/issues/*.yml validate, in all three locales
  · every enabled pack's domain reaches an issue, or is named here as deliberately not one
  · every alert rule a cross-domain pack ships is claimed by an issue, or named here
  · the line each issue names is the same number as the pack rule it points at
  · a synthetic tap-water issue loads and appears, with no code change anywhere
  · NODE_ISSUES parsing: unknown names dropped, empty falls back, duplicates collapse

Run: PACKS_DIR=packs PYTHONPATH=app python3 tests/test_issues.py
"""
import copy
import logging
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
os.environ.setdefault("PACKS_DIR", "packs")
sys.path.insert(0, str(ROOT / "app"))

import issues as I  # noqa: E402
import packs        # noqa: E402

# order() logs every dropped name, which is the point of it — but this test drops names on purpose
# seven times and the reasons belong in the assertions, not above them.
logging.getLogger("planetai.issues").setLevel(logging.ERROR)

fails = []
DECL = I.load()

# --- the five shipped files validate -------------------------------------------------------------
# Since 23 Oct 2026 an issue ships in the pack that watches it (packs/<id>/issue.yml), read while that pack is on.
OWNER = {"air": "air-quality", "heat": "heat", "land": "earth", "coast": "coast", "water": "terrain", "energy": "energy"}
for want, pk in OWNER.items():
    if want not in DECL:
        raw = yaml.safe_load((ROOT / f"packs/{pk}/issue.yml").read_text()) or {}
        fails += [f"packs/{pk}/issue.yml: {b}" for b in I._problems(want, raw)] or \
                 [f"packs/{pk}/issue.yml does not load"]
shipped = {yaml.safe_load(p.read_text()).get("key") for p in (ROOT / "packs").glob("*/issue.yml")}
for extra in shipped - set(DECL):
    fails.append(f"an issue.yml declares {extra!r}, which did not validate")
assert not list((ROOT / "app/issues").glob("*.yml")), "the core ships no issue of its own; each is its pack's"
assert all(yaml.safe_load((ROOT / f"packs/{pk}/issue.yml").read_text())["key"] == k for k, pk in OWNER.items())

# update.sh step 5d: a node that lists its packs keeps the issues it draws, by gaining the pack that ships each one.
import os as _os, subprocess as _sp, tempfile as _tf
_u = open(ROOT / "update.sh").read()
_step = _u[_u.index("# 5d."):_u.index("# 5e.")]
_STUB = r"""
pq() {   # the settings table, as a key=value file
  if [[ "$1" == SELECT* ]]; then k="$(sed -E "s/.*key = '([A-Z_]+)'.*/\1/" <<< "$1")"; sed -n "s/^${k}=//p" "$DB"
  else add="$(sed -E "s/.*\|\| ',([a-z-]+)'.*/\1/" <<< "$1")"; sed -i.bak -E "s/^(PACKS_ENABLED=.+)$/\1,${add}/" "$DB"; rm -f "$DB.bak"; fi
}
"""
def _5d(db, env):
    with _tf.TemporaryDirectory() as t:
        open(f"{t}/db", "w").write(db); open(f"{t}/.env", "w").write(env)
        _sp.run(["bash", "-c", "set -euo pipefail\n" + _STUB + _step], cwd=t, env={**_os.environ, "DB": f"{t}/db"},
                capture_output=True, text=True, check=True)
        return open(f"{t}/db").read(), open(f"{t}/.env").read()
_db, _ = _5d("NODE_ISSUES=air,heat\nPACKS_ENABLED=smartcitizen,heat\n", "")
assert _db.endswith("PACKS_ENABLED=smartcitizen,heat,air-quality\n"), _db
assert _5d(_db, "")[0] == _db, "a second update changed the list again"
_, _env = _5d("", "NODE_ISSUES=\nPACKS_ENABLED=heat\n")
assert "PACKS_ENABLED=heat,air-quality,coast,earth,terrain,energy" in _env, "NODE_ISSUES empty draws every issue: every owner"
# Every shipped issue's pack is in 5d's list: on 23 Oct 2026 `water` shipped without it, so naming water in a node's
# NODE_ISSUES drew nothing on a node that lists its packs (node #1 does).
_pairs = set(_step.split("for owned in ", 1)[1].split(";", 1)[0].split())
assert _pairs == {f"{k}:{pk}" for k, pk in OWNER.items()}, _pairs
assert _5d("NODE_ISSUES=air\n", "PACKS_ENABLED=\n") == ("NODE_ISSUES=air\n", "PACKS_ENABLED=\n"), "an empty list is every pack"
print("  update.sh 5d: a node that lists its packs gains the pack of each issue it draws, once")

# The validator has to actually refuse things, or "it validates" means nothing. Ten ways in.
BREAKS = {
    "no kind": lambda d: d.pop("kind"),
    "no compare mode": lambda d: d["compare"].pop("mode"),
    "verb with no verbs": lambda d: d["sentences"]["en"].pop("verbs"),
    "a where for a fifth distance": lambda d: d.__setitem__("where", {"en": {"street": "x"}}),
    "a fifth distance": lambda d: d["distances"].__setitem__("street", None),
    "an unfillable placeholder": lambda d: d["sentences"]["en"]["attribution"].__setitem__("clear", "{room} µg"),
    "a line with no source": lambda d: d["line"].pop("source"),
    "a rule id with no pack": lambda d: d["packs"]["rules"].append("digest"),
    "one locale missing": lambda d: d["sentences"].pop("id"),
    "apparent on one metric": lambda d: d["distances"]["room"].__setitem__("metrics", ["temp"]),
}
for name, break_it in BREAKS.items():
    d = yaml.safe_load((ROOT / "packs/air-quality/issue.yml").read_text())
    if name == "apparent on one metric":
        d["distances"]["room"]["function"] = "apparent"
    try:
        break_it(d)
    except Exception:                                   # a break that no longer applies to this file
        fails.append(f"the validator's own test case {name!r} could not be set up")
        continue
    if not I._problems("air", d):
        fails.append(f"the validator accepts a declaration with {name}")

# --- the hero contract refuses what the page could not draw -------------------------------------
# Coast, because it is the issue with distances missing: a rule dot or a numeral naming the room is
# a hero the page would have to invent a number for.
HERO_BREAKS = {
    "a sign that is not in signs.svg": lambda d: d["hero"].__setitem__("sign", "sign-surf"),
    "a pictogram that is not in signs.svg": lambda d: d["hero"].__setitem__("pictogram", "pix-surf"),
    "a rule dot at a distance it lacks": lambda d: d["hero"]["rule"]["dots"].append("room"),
    "a numeral that is neither a distance nor a readout": lambda d: d["hero"].__setitem__("numeral", "tide"),
    "a numeral at a distance it lacks": lambda d: d["hero"].__setitem__("numeral", "yard"),
    "a line on the rule with no line declared": lambda d: d["hero"]["rule"].__setitem__("line", True),
    "a clock that is neither": lambda d: d["hero"].__setitem__("clock", "tide"),
    "one end word": lambda d: d["hero"]["rule"]["ends"].__setitem__("es", ["en calma"]),
}
for name, break_it in HERO_BREAKS.items():
    d = yaml.safe_load((ROOT / "packs/coast/issue.yml").read_text())
    break_it(d)
    if not I._problems("coast", d):
        fails.append(f"the validator accepts a hero with {name}")
_ok = yaml.safe_load((ROOT / "packs/coast/issue.yml").read_text())
_ok["hero"]["numeral"] = "swell_height_m"
if I._problems("coast", _ok):
    fails.append("the validator refuses a hero whose numeral is one of the issue's own readouts")
_ok.pop("hero")
if I._problems("coast", _ok):
    fails.append("the validator refuses an issue with no hero; it is optional, and such an issue never leads")

# --- every pack reaches an issue, or is named as not one ------------------------------------------
# A pack domain that is deliberately outside the environmental picture. Weather feeds air and heat
# (wind for attribution, the forecast for the day ahead) but is not itself something a place is
# better or worse at; place is the ground everything sits on; governance is the loop and the Index;
# repair is a catalogue somebody maintains, not a quality of the air, water or land here.
NOT_ISSUES = {"weather", "place", "governance", "repair", "predict"}
# Alert rules from cross-domain packs, or from packs with no domain at all, that belong to no issue.
# trust is the node's own instruments: whether they are frozen, missing hours, or disagreeing.
UNMAPPED_RULES = {
    "trust/channel_dead", "trust/coverage_low", "trust/peer_disagreement",
}
claimed_domains = {dom for d in DECL.values() for dom in d["packs"]["domains"]}
claimed_rules = {r for d in DECL.values() for r in (d["packs"]["rules"] or [])}

manifests = {m["id"]: m for m in packs.manifests()}
if not manifests:
    fails.append("no packs loaded — run with PACKS_DIR=packs from the repo root")
for pid, m in manifests.items():
    dom = m.get("domain")
    if dom in claimed_domains or dom in NOT_ISSUES:
        continue
    # cross-domain, or a pack with no domain: every alert it ships must be claimed rule by rule
    for r in packs.alerts():
        if not r["id"].startswith(pid + "/"):
            continue
        if r["id"] not in claimed_rules and r["id"] not in UNMAPPED_RULES:
            fails.append(f"{r['id']} belongs to no issue. Add it to an issue's packs.rules, or to "
                         f"UNMAPPED_RULES in this test with the reason it is not an issue.")
for r in sorted(claimed_rules):
    if r not in {a["id"] for a in packs.alerts()}:
        fails.append(f"an issue claims {r}, which no enabled pack ships")
for dom in sorted(claimed_domains):
    if dom not in {m.get("domain") for m in manifests.values()}:
        fails.append(f"an issue claims the pack domain {dom!r}, which no enabled pack declares")

# --- the line is the pack's own number -----------------------------------------------------------
# No pack declares a threshold as data (`thresholds:` is prose in both pack.yaml files that have
# one), so each issue writes its line down and names the rule whose SQL carries the same number.
# This is the gate that keeps the two from drifting; it is why retyping the number is safe.
for key, d in DECL.items():
    line = d.get("line")
    if not line:
        continue
    ref = line.get("sql")
    if not ref:
        fails.append(f"{key}: line has no sql: pointer, so nothing holds it to the pack's own rule")
        continue
    pack, _, rule = ref.partition("/")
    hit = next((r for r in packs.rules() if r["id"] == ref), None)
    if not hit:
        fails.append(f"{key}: line.sql names {ref}, which is not a rule any enabled pack ships")
        continue
    n = line["value"]
    body = str(hit.get("sql", ""))
    if not re.search(rf"(?<![\d.]){re.escape(str(n))}(?![\d])", body):
        fails.append(f"{key}: the line is {n} but {ref}'s SQL does not contain that number. One of "
                     f"the two moved; they must say the same thing.")

# --- a fifth issue is a fifth file ---------------------------------------------------------------
# Tap water, not `water`: since 23 Oct 2026 the terrain pack ships a real `water` issue (where rain runs), so the
# synthetic one needs a key of its own.
WATER = {
    "name": {"en": "Tap water", "id": "Air bersih", "es": "Agua del grifo"},
    "kind": "sensed", "metric": "turbidity", "unit": "NTU", "dp": 1,
    "compare": {"mode": "ratio", "margin": 1.5},
    "line": {"value": 5, "unit": "NTU", "source": "WHO drinking-water guideline", "sql": None},
    "packs": {"domains": ["tapwater"], "rules": []},
    "distances": {
        "room": {"from": "stats", "place": "room", "metrics": ["turbidity"], "field": "mean_15m",
                 "aggregate": "mean"},
        "yard": None, "ring": None,
        "region": None,
    },
    "sentences": {loc: {"attribution": {c: "{n} {unit} {where}. {cmp}" for c in I.CLASSES},
                        "state": {"none": "No water sensor here yet."}} for loc in I.LOCALES},
    "empty": {loc: "No water sensor here yet." for loc in I.LOCALES},
}
with tempfile.TemporaryDirectory() as tmp:
    for k, pk in OWNER.items():                       # the five shipped issues, as files in one directory
        shutil.copy(ROOT / f"packs/{pk}/issue.yml", Path(tmp) / f"{k}.yml")
    (Path(tmp) / "tapwater.yml").write_text(yaml.safe_dump(WATER, allow_unicode=True))
    five = I.load(tmp)
    if "tapwater" not in five:
        fails.append("a synthetic tapwater.yml did not load — adding an issue is not one file after all")
    elif five["tapwater"]["name"]["en"] != "Tap water":
        fails.append("tapwater.yml loaded but its name did not survive")
    if len(five) != len(DECL) + 1:
        fails.append(f"loading six files gave {len(five)} issues")
    got, dropped = I.order("air,tapwater,heat", five)
    if got != ["air", "tapwater", "heat"]:
        fails.append(f"NODE_ISSUES=air,tapwater,heat gave {got} — a new issue must be orderable at once")
    if dropped:
        fails.append(f"nothing should have been dropped, but {dropped} was")

# --- NODE_ISSUES parsing -------------------------------------------------------------------------
for declared, want_order, want_dropped in [
    ("air,heat,land,coast", ["air", "heat", "land", "coast"], []),
    ("heat,air", ["heat", "air"], []),
    (" heat , air ", ["heat", "air"], []),                       # a keeper's spaces
    ("air,watar,heat", ["air", "heat"], ["watar"]),              # a typo is dropped, never fatal
    ("air,air,heat", ["air", "heat"], []),                       # said twice, drawn once
    ("", sorted(DECL), []),                                       # empty falls back to the files' order
    ("watar", sorted(DECL), ["watar"]),                           # every name unknown: still a page
]:
    got, dropped = I.order(declared, DECL)
    if got != want_order:
        fails.append(f"NODE_ISSUES={declared!r} ordered {got}, expected {want_order}")
    if dropped != want_dropped:
        fails.append(f"NODE_ISSUES={declared!r} dropped {dropped}, expected {want_dropped}")

# --- the four distances have ONE vocabulary ---------------------------------------------------------------------
#
# A column headed YARD above a sentence reading "on the wall outside" is two names for one place on
# one screen, and English was the only language that had them: Decision 6 gave it the system's own
# words and gave the household's to the other two. Half of that is reversed — the headings are the
# sentence's nouns now, in all three — and this is what keeps them from drifting apart again.
#
# The API keys are deliberately NOT part of it. `room/yard/ring/region` are what /issues.distances
# publishes, what every stack is keyed on and what a pack's `where:` block overrides. Renaming them
# would be a wire break to fix a wording problem.
for _loc in I.LOCALES:
    if set(I.LABEL_WORDS.get(_loc, {})) != set(I.DISTANCES):
        fails.append(f"LABEL_WORDS[{_loc}] does not carry exactly the four distances")
        continue
    for _d in I.DISTANCES:
        _label, _noun = I.LABEL_WORDS[_loc][_d], I.NOUN_WORDS[_loc][_d]
        if not _label.strip():
            fails.append(f"LABEL_WORDS[{_loc}][{_d}] is blank")
        # The heading must be the noun the sentence uses, allowing the article the sentence needs
        # and the heading does not: "the street" -> "street", "la calle" -> "calle".
        if _label.lower() not in _noun.lower():
            fails.append(f"LABEL_WORDS[{_loc}][{_d}] is {_label!r} but the sentence says {_noun!r} — "
                         f"one place, two names, on one screen")
if set(I.DISTANCES) != {"room", "yard", "ring", "region"}:
    fails.append(f"the API keys changed to {I.DISTANCES}: that is a wire break, not a wording change")

# --- every issue says its pack, its time and whether it can be used -------------------------------
import json  # noqa: E402
import math  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402

import usable as U  # noqa: E402
from issues import engine  # noqa: E402


class _Settings:
    def __init__(self, **kw):
        self.kw = kw

    def get(self, k, d=None):
        return self.kw.get(k, d)

    def num(self, k, d=None):
        return float(self.kw.get(k, d))


os.environ.pop("NODE_TZ", None)
OLD_WATCHED = {"state", "watched", "reason", "reason_text", "name", "kind", "metric", "unit", "dp", "about",
               "headline", "stack", "line", "attribution", "trend", "moved", "open_asks", "asking", "series",
               "buckets", "readouts", "provenance", "sentence", "title", "tagline", "hero", "usual", "usual_absent"}
OLD_UNWATCHED = (OLD_WATCHED - {"metric", "about", "headline", "trend", "moved", "buckets"})
NEW = {"pack", "time", "usable"}
WATCHED = {"care"}                            # who should take care, from the pack's own issue.yml
CELL = {"value", "n", "source", "provenance", "age_minutes", "sensors", "outliers"}
TIME = {"at", "from", "to", "grain", "beat", "status", "due", "this_hour", "word"}

FIXTURES = sorted((ROOT / "app/issues/fixtures").glob("*.json"))
seen = 0
for f in FIXTURES:
    snap = json.loads(f.read_text())
    now = datetime.fromisoformat(snap["as_of"])
    for declared in ("", "air"):             # "air" leaves the others unwatched
        body = engine.replay(snap, _Settings(NODE_ISSUES=declared), DECL)
        for key, it in body["issues"].items():
            where = f"{f.stem} {key} (NODE_ISSUES={declared!r})"
            seen += 1
            assert it["pack"] == OWNER[key], (where, it.get("pack"))
            assert set(it) == (OLD_WATCHED | WATCHED if it["watched"] else OLD_UNWATCHED) | NEW, (where, sorted(it))
            for c in it["stack"].values():
                assert c is None or set(c) - {"extra"} == CELL, (where, sorted(c))
            t, u = it["time"], it["usable"]
            assert set(t) == TIME, (where, sorted(t))
            at = datetime.fromisoformat(t["at"]) if t["at"] else None
            assert t["status"] == U.timing(at, t["beat"], now), where
            assert t["grain"] == U.grain_of(t["beat"]), where
            assert t["this_hour"] is U.this_hour(at, now), where
            assert t["word"] == U.time_word(at, t["grain"], now, "UTC"), where
            assert u == U.verdict(at, t["status"], u["free"], u["whole"], u["agrees"]), where
            assert u["agrees"] is None and u["whole"] in (None, False), (where, u)     # a capture has no week
            if not it["watched"]:
                assert t == {"at": None, "from": None, "to": None, "grain": "hour", "beat": None, "status": "none", "due": None,
                             "this_hour": False, "word": None}, (where, t)
                assert u == U.verdict(None, "none", True, None, None), where
            elif it["stack"][it["headline"]] is None:
                assert at is None and t["status"] == "none", where
assert seen >= 8 * 6 * 2, seen
assert any(i["time"]["at"] for i in body["issues"].values()), "no fixture dates any figure"
assert engine.replay(json.loads(FIXTURES[0].read_text()), _Settings(), {"x": {**DECL["air"]}})["issues"]["x"]["pack"] \
    == "air-quality"
_bare = {k: v for k, v in DECL["air"].items() if k != "pack"}       # a file no pack ships
assert engine.replay(json.loads(FIXTURES[0].read_text()), _Settings(), {"x": _bare})["issues"]["x"]["pack"] is None

assert [U.grain_of(b) for b in (None, "soon", "PT5M", "PT23H", "P1D", "P27D", "P28D", "P30D", "P364D", "P1Y",
                                "once")] \
    == ["hour", "hour", "hour", "hour", "day", "day", "month", "month", "month", "year", "once"]


def _pairs(n, here=lambda i: i % 7, other=lambda i: i % 7):
    return [{"here": here(i), "other": other(i)} for i in range(n)]


assert U.agreement(_pairs(47)) is None and U.agreement(_pairs(48)) is True
assert U.agreement(_pairs(47) + [{"here": None, "other": 1.0}, {"here": 1.0, "other": None}]) is None
_x = lambda i: 1 if i % 4 < 2 else -1                     # noqa: E731
_z = lambda i: 1 if i % 2 == 0 else -1                    # noqa: E731
# with _x and _z unrelated, 3x + 4z correlates with x at exactly 3/5
assert U.agreement(_pairs(48, _x, lambda i: 3 * _x(i) + 4 * _z(i))) is True
assert U.agreement(_pairs(48, _x, lambda i: 2.99 * _x(i) + 4 * _z(i))) is False
assert U.agreement(_pairs(48, _x, lambda i: -_x(i))) is False
assert U.agreement(_pairs(48, lambda i: 0.1, lambda i: i)) is None
assert U.agreement(_pairs(48, lambda i: i, lambda i: 0.1)) is None
assert U.whole_week(60.0, 0, 60) is True and U.whole_week(59.9, 0, 60) is False
assert U.whole_week(100.0, 1, 60) is False and U.whole_week(None, 1, 60) is False
assert U.whole_week(None, 0, 60) is None

_rule = next(r for r in yaml.safe_load((ROOT / "config/rules.yml").read_text()) if r["id"] == "trust/coverage_low")
assert re.findall(r"WHERE 100\.0 \* hours / (\d+) < (\d+)", _rule["sql"]) \
    == [(str(U.WEEK_HOURS), str(U.COVERAGE_FLOOR))], "the floor here and the rule's have parted"
print(f"  issues: {len(FIXTURES)} captures give every issue its pack, time and verdict, and keep their old keys")

# --- the two reads a live node adds ---------------------------------------------------------------
NOW = datetime(2026, 1, 9, 12, 30, tzinfo=timezone.utc)
HOUR0 = NOW.replace(minute=0)
WEEK = [HOUR0 - timedelta(hours=i) for i in range(168)]


class _Live(engine.Replay):
    """The snapshot's five tables, and the two reads a capture cannot answer."""

    def __init__(self, snap, week, pairs):
        super().__init__(snap)
        self.extra = (("array_agg(r.bucket)", week), ("WITH here AS", pairs))

    def execute(self, sql, args=()):
        for needle, rows in self.extra:
            if needle in sql:
                self.rows = [dict(r) for r in rows]
                return
        super().execute(sql, args)


def _live(metrics, model, minutes=2, licence=None, hours=168, older=True, here=None, there=None, flat=None,
          cadence="PT5M", at="room"):
    """One sensor in a room or a yard (`at`), or none for "region", a model point for the region, and a week of hourly
    pairs from the outdoor sensors and the model. All made up."""
    indoor = at == "room"
    last = NOW - timedelta(minutes=minutes)
    stats = [{"sensor_id": "room-1", "metric": m, "indoor": indoor, "local": True, "kind": "sensor", "name": "Sensor 1",
              "lat": None, "lon": None, "silent_minutes": minutes, "last_ts": last, "mean_15m": v}
             for m, v in zip(metrics, (28.0, 70.0))]
    obs = [{"sensor_id": model, "metric": f"{m}_model", "value": v, "ts": NOW - timedelta(minutes=30),
            "name": "A model", "kind": "model", "local": False, "cadence": "PT1H", "meta": None}
           for m, v in zip(metrics, (29.0, 60.0))]
    held = flat if callable(flat) else lambda i: flat         # one value for every hour, or one for each
    hourly = [{"bucket": b, "sensor_id": "room-1", "metric": m, "indoor": indoor, "local": True, "kind": "sensor",
               "mean": 10.0, "min": held(i) if flat is not None else 9.0, "max": held(i) if flat is not None else 11.0,
               "n": 12} for i, b in enumerate(WEEK[:24]) for m in metrics]
    meta = {"licence": licence} if licence else None
    week = [{"sensor_id": "room-1", "local": True, "indoor": indoor, "metric": m, "hours": WEEK[:hours], "older": older,
             "cadence": cadence, "meta": meta} for m in metrics]
    week += [{"sensor_id": "room-2", "local": True, "indoor": True, "metric": m, "hours": WEEK, "older": True,
              "cadence": "PT1M", "meta": None} for m in metrics]      # a sensor behind no figure here
    here = here or {m: lambda i: 20 + i % 9 for m in metrics}
    there = there or here
    pairs = [{"sensor_id": s, "bucket": b, "metric": m + tail, "v": f[m](i)}
             for i, b in enumerate(WEEK)
             for s, tail, f in ((None, "", here), (model, "_model", there)) for m in metrics]
    if at == "region":
        stats, hourly, week = [], [], []
    snap = {"stats": stats, "observations": obs, "alerts": [], "actions": [], "readings_1h": hourly}
    return _Live(snap, week, pairs)


def _one(key, cur, **settings):
    return engine.compute(cur, _Settings(**settings), {key: DECL[key]}, now=NOW)["issues"][key]


def _air(**kw):
    return _one("air", _live(["pm25"], "cams-point", **kw))


_AT = NOW - timedelta(minutes=2)
_NO = {"pm25": lambda i: 20 - i % 9}                      # the model moves against the sensors
it = _air()
assert it["headline"] == "room" and it["time"]["at"] == _AT.isoformat(), it["time"]
assert it["time"] == {"at": _AT.isoformat(), "from": None, "to": None, "grain": "hour", "beat": "PT5M",
                      "status": "on_time", "due": "2026-01-09T13:28:00+00:00", "this_hour": True,
                      "word": {"en": "today", "id": "hari ini", "es": "hoy"}}, it["time"]
# a room's figure: the outdoor sensors agreeing with the model says nothing about it
assert it["usable"] == U.verdict(_AT, "on_time", True, True, None) and it["usable"]["word"] == "usable", it["usable"]
assert _air(there=_NO)["usable"] == it["usable"]
u = _air(licence="non-commercial")["usable"]
assert u == U.verdict(_AT, "on_time", False, True, None) and u["word"] == "with_care", u
assert _air(licence="CC-BY 4.0")["usable"]["free"] is True
u = _air(hours=100)["usable"]                             # 100 of 168 hours is under the floor, 101 is not
assert u == U.verdict(_AT, "on_time", True, False, None) and u["word"] == "with_care", ("a holed room", u)
assert _air(hours=101)["usable"]["whole"] is True
it = _air(minutes=90)
assert it["time"]["status"] == "due" and it["usable"]["word"] == "with_care", (it["time"], it["usable"])
assert it["usable"] == U.verdict(NOW - timedelta(minutes=90), "due", True, True, None)
u = _air(older=False)["usable"]
assert u["whole"] is None and u["word"] == "with_care", u
u = _air(flat=4.0)["usable"]                              # a channel that did not move all day
assert u["whole"] is False and u["agrees"] is None and u["word"] == "with_care", ("a stuck room", u)
assert _air(flat=0.0)["usable"]["whole"] is True, "a floor of zero is not a freeze"
u = _air(flat=lambda i: 9.0 + i % 3, cadence="PT1H")["usable"]     # one reading an hour: least and most are the same
assert u["whole"] is True and u["word"] == "usable", ("a sensor that reads once an hour is not stuck", u)
# an outdoor sensor's figure is one of the two things compared, so agreement counts for it
it = _air(at="yard")
assert it["headline"] == "yard" and it["usable"] == U.verdict(_AT, "on_time", True, True, True), it
u = _air(at="yard", hours=100)["usable"]
assert u == U.verdict(_AT, "on_time", True, False, True) and u["word"] == "usable", "agreement is enough on its own"
u = _air(at="yard", hours=100, there=_NO)["usable"]
assert u == U.verdict(_AT, "on_time", True, False, False) and u["word"] == "with_care", u
# and so is the region's own model
_MODELLED = NOW - timedelta(minutes=30)
it = _air(at="region")
assert it["headline"] == "region" and it["usable"] == U.verdict(_MODELLED, "on_time", True, None, True), it
assert it["usable"]["word"] == "usable", it["usable"]
u = _air(at="region", there=_NO)["usable"]
assert u["agrees"] is False and u["word"] == "with_care", u
assert _air(cadence=None)["time"]["beat"] is None
_two = _live(["pm25"], "cams-point")     # a second room sensor, slower and read longer ago
_two.snapshot["stats"].append({**_two.snapshot["stats"][0], "sensor_id": "room-3", "silent_minutes": 40,
                               "last_ts": NOW - timedelta(minutes=40)})
_two.extra = (("array_agg(r.bucket)", _two.extra[0][1] + [{**_two.extra[0][1][0], "sensor_id": "room-3",
                                                          "cadence": "PT1H"}]), _two.extra[1])
it = _one("air", _two)
assert it["stack"]["room"]["sensors"] == ["room-1", "room-3"], it["stack"]["room"]
assert (it["time"]["at"], it["time"]["beat"]) == (_AT.isoformat(), "PT5M"), "the newest reading, the shortest beat"
it = engine.compute(_live(["pm25"], "cams-point"), _Settings(NODE_ISSUES="heat"),     # air is not watched here
                    {k: DECL[k] for k in ("air", "heat")}, now=NOW)["issues"]["air"]
assert not it["watched"] and it["time"]["at"] is None and it["usable"]["word"] == "not_yet", it
# heat compares felt temperatures: with the temperature flat on both sides, only the function makes either side move
_heat = {"temp": lambda i: 28.0, "humidity": lambda i: 50 + i % 30}
it = _one("heat", _live(["temp", "humidity"], "om-point", here=_heat, at="yard"))
assert it["headline"] == "yard" and it["usable"]["agrees"] is True, it["usable"]
# each side is worked out by its own function: here one side reads two metrics, the other one already worked out
_felt = lambda i: engine.apparent(28.0, 50 + i % 30)
for lone in ("region", "yard"):
    decl = copy.deepcopy(DECL["heat"])
    for x in decl["distances"].values():
        if (x.get("from") == "observations") == (lone == "region") and x.get("function"):
            x["metrics"] = [x["metrics"][0]]
            del x["function"]
    cur = _live(["temp", "humidity"], "om-point", at="yard",
                here={**_heat, "temp": _felt} if lone == "yard" else _heat,
                there={**_heat, "temp": _felt} if lone == "region" else _heat)
    it = engine.compute(cur, _Settings(), {"heat": decl}, now=NOW)["issues"]["heat"]
    assert it["headline"] == "yard" and it["usable"]["agrees"] is True, (lone, it["usable"])
# a sensor nothing was read about says nothing of its licence
def _unread(at):
    cur = _live(["pm25"], "cams-point", at=at)
    cur.extra = cur.extra[1:]                      # the week is refused, as a failed read would be
    return _one("air", cur)


it = _unread("room")
assert it["usable"] == U.verdict(_AT, "on_time", False, None, None) and it["usable"]["word"] == "with_care", it["usable"]
assert _unread("region")["usable"]["free"] is True, "a model's row is in the observations"
_half = _live(["pm25"], "cams-point")
_half.snapshot["stats"].append({**_half.snapshot["stats"][0], "sensor_id": "room-3"})
assert _one("air", _half)["usable"]["free"] is False, "one sensor of the two has no row"
_earth = {"latest": {"share_over_threshold": 0.01, "threshold": 0.2, "year_a": 2024, "year_b": 2025,
                     "computed_at": NOW.isoformat()}}
it = engine.compute(_live(["pm25"], "cams-point"), _Settings(), {"land": DECL["land"]}, earth=_earth,
                    now=NOW)["issues"]["land"]
assert it["stack"][it["headline"]]["sensors"] == ["earth"] and it["usable"]["free"] is True, (it["headline"], it["usable"])
print("  issues: a live node works out whole, free and agrees from two reads")

print("\n".join(f"  x {f}" for f in fails) or
      f"  issues: {len(DECL)} declarations validate in {len(I.LOCALES)} locales; "
      f"{len(manifests)} packs all reach an issue or are named as not one; every line matches its "
      f"pack's SQL; a fifth issue is one file")
sys.exit(1 if fails else 0)
