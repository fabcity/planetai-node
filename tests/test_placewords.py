"""app/placewords.py: what a node that is not a house calls itself.

A community or district node (NODE_KIND) rewrites the house words in its sentence templates, per language, before any
name is put in; a home, a business or a node that never said keeps every word. The words are Tomas's (25 Nov 2026,
specs/2026-11-25-community-words-and-child-kits-design.md).

    PYTHONPATH=app python3 tests/test_placewords.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
os.environ.pop("NODE_KIND", None)

import placewords as pw  # noqa: E402

fails = 0


def check(ok, msg):
    global fails
    print(("  ok  " if ok else "  FAIL ") + msg)
    fails += 0 if ok else 1


def kind(k):
    if k is None:
        os.environ.pop("NODE_KIND", None)
    else:
        os.environ["NODE_KIND"] = k


# ---- which kinds are a house
for k, house in ((None, True), ("", True), ("home", True), ("business", True), ("Home ", True),
                 ("community", False), ("district", False), ("Community", False)):
    kind(k)
    check(pw.is_house() is house, f"NODE_KIND={k!r} is {'a house' if house else 'not a house'}")
check(pw.is_house("community") is False and pw.is_house("home") is True, "is_house takes a kind directly too")
kind(None)
for k, own in ((None, "base"), ("home", "base"), ("business", "base"), ("community", "community"), ("district", "city")):
    check(pw.own_scale(k) == own, f"own_scale({k!r}) == {own!r}")

# ---- the approved rows, each language, a leading capital kept
ROWS = [
    ("en", "under this house's own heat line", "under the heat line set here"),
    ("en", "Somebody in the house has answered 3.", "Somebody here has answered 3."),
    ("en", "This house has 2 stations, and 4 within a kilometre.", "This node has 2 stations, and 4 within a kilometre."),
    ("en", "Fine dust in the house", "Fine dust indoors"),
    ("en", "the probes in this house", "the probes in this place"),
    ("en", "The house crossed the line earlier today.", "This place crossed the line earlier today."),
    ("id", "Rumah ini punya 2 stasiun.", "Tempat ini punya 2 stasiun."),
    ("id", "Seseorang di rumah telah menjawab 3.", "Seseorang di sini telah menjawab 3."),
    ("id", "debu di dalam rumah", "debu di dalam ruangan"),
    ("es", "Esta casa tiene 2 estaciones.", "Este lugar tiene 2 estaciones."),
    ("es", "Alguien en la casa ha respondido 3.", "Alguien aquí ha respondido 3."),
    ("es", "el polvo en la casa", "el polvo en este lugar"),
]
for loc, before, after in ROWS:
    got = pw.swap(before, loc)
    check(got == after, f"{loc}: {before!r} -> {after!r} (got {got!r})")

# ---- Spanish and Indonesian sentences read as sentences (final review, 25 Nov 2026): "En casa" is never "En lugar"
for loc, before, after in (("es", "En casa está {verb}", "Aquí está {verb}"),
                           ("es", "El aire en casa está {verb}", "El aire aquí está {verb}"),
                           ("es", "y también en casa.", "y también aquí."),
                           ("id", "Udara di rumah {verb}", "Udara di sini {verb}"),
                           ("id", "Rumah menahan debu dari jalan", "Tempat ini menahan debu dari jalan"),
                           ("en", "nothing in the house measures the sea", "nothing here measures the sea")):
    got = pw.swap(before, loc)
    check(got == after, f"{loc}: {before!r} -> {after!r} (got {got!r})")
for loc, s in (("es", "fuera de casa"), ("id", "rumah sakit"), ("en", "a house nearby")):
    check(pw.swap(s, loc) == s, f"{loc}: {s!r} is left for a phrase row, never a bare word")
for loc, label, place in (("en", "house", "place"), ("id", "rumah", "tempat ini"), ("es", "casa", "lugar")):
    check(pw.swap(label, loc, labels=True) == place, f"{loc}: the distance label {label!r} -> {place!r}")

# ---- words that only contain the word are left alone
for loc, s in (("en", "Lighthouse Road"), ("en", "Warehouse 4"), ("en", "household"), ("es", "casada"),
               ("id", "perumahan")):
    check(pw.swap(s, loc) == s, f"{loc}: {s!r} is not touched")

# ---- swap_tree walks dicts and lists, keeps everything that is not a string
tree = {"a": "this house", "b": ["the house", 3, None], "c": {"d": "In the house"}}
out = pw.swap_tree(tree, "en")
check(out == {"a": "this place", "b": ["this place", 3, None], "c": {"d": "Indoors"}}, f"swap_tree: {out}")
check(tree["a"] == "this house", "swap_tree leaves its input as it was")

# ---- Localized: the house reads its templates as written; a place reads them swapped, and follows a change of kind
T = pw.Localized({"en": {"line": "this house's own heat line"}, "id": {"x": "rumah ini"}})
kind("home")
check(T["en"] == {"line": "this house's own heat line"}, "home: T['en'] as written")
kind("community")
check(T["en"] == {"line": "the heat line set here"}, "community: T['en'] swapped")
check(T.get("id") == {"x": "tempat ini"}, "community: T.get('id') swapped")
check(T.get("es", "none") == "none", "a missing language returns the default")
kind("home")
check(T["en"] == {"line": "this house's own heat line"}, "back to home: as written again (the cache keys on the kind)")
kind(None)

# ---- say: one string the code writes itself, as written on a house and swapped elsewhere
kind("home")
check(pw.say("the probes in this house") == "the probes in this house", "home: say() keeps the words")
kind("district")
check(pw.say("the probes in this house") == "the probes in this place", "district: say() swaps them")
check(pw.say("Esta casa", "es") == "Este lugar", "district: say() takes a language")
kind(None)

# ---- the sweep: every template the engine reads, the core's tables and every pack's sentences, per language
os.environ.setdefault("PACKS_DIR", str(ROOT / "packs"))
os.environ.setdefault("RULES_PATH", str(ROOT / "config" / "rules.yml"))
import re  # noqa: E402
import issues  # noqa: E402

HOUSE = {"en": re.compile(r"\bhouse\b", re.I), "id": re.compile(r"\brumah\b", re.I), "es": re.compile(r"\bcasa\b", re.I)}


def strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from strings(v)


TABLES = {n: getattr(issues, n) for n in
          ("WHERE_WORDS", "NOUN_WORDS", "LABEL_WORDS", "DIGEST_WORDS", "SIMPLE_WORDS", "REASON_WORDS")}
for name, t in TABLES.items():
    check(isinstance(t, pw.Localized), f"{name} is read through Localized")
    for loc in ("en", "id", "es"):
        kind("home")
        check(t.get(loc) == dict.get(t, loc), f"home: {name}.{loc} as written")
        kind("community")
        left = [s for s in strings(t.get(loc)) if HOUSE[loc].search(s)]
        check(not left, f"community: {name}.{loc} has no house word left {left[:2]}")


def per_language(o, path=""):
    """(path, language, string) for every string under a field written per language."""
    if isinstance(o, dict):
        if {"en", "id", "es"} <= set(o):
            for loc in ("en", "id", "es"):
                for s in strings(o[loc]):
                    yield path, loc, s
        for k, v in o.items():
            if k not in ("en", "id", "es"):
                yield from per_language(v, f"{path}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from per_language(v, f"{path}[{i}]")


files = sorted((ROOT / "packs").glob("*/issue.yml")) + sorted((ROOT / "app/issues").glob("*.yml"))
check(len(files) >= 5, f"the sweep reads {len(files)} issue files")
for f in files:
    got = {}
    issues._read(f, f.stem if f.parent.name == "issues" else f.parent.name, got, pack=None)
    kind("home")
    check(issues.for_kind(got) is got, f"home: {f.parent.name}/{f.name} is given back as it was")
    kind("community")
    left = [(p, loc, s[:60]) for p, loc, s in per_language(issues.for_kind(got)) if HOUSE[loc].search(s)]
    check(not left, f"community: {f.parent.name}/{f.name} has no house word in any language {left[:2]}")
kind("community")
for loc in ("en", "id", "es"):
    for d in issues.DISTANCES:
        lab, noun = issues.LABEL_WORDS[loc][d], issues.NOUN_WORDS[loc][d]
        check(lab.lower() in noun.lower(), f"community: {loc} label {lab!r} is inside its noun {noun!r}")
kind(None)

# ---- every rule, as each role reads it, in each language
import ast  # noqa: E402
import packs  # noqa: E402

_src = ast.parse((ROOT / "app" / "main.py").read_text())
_ns = {"placewords": pw}
exec(compile(ast.Module([n for n in _src.body if isinstance(n, ast.FunctionDef) and n.name == "rule_text"], []),
             "main.py", "exec"), _ns)
rule_text = _ns["rule_text"]

HOUSEHOLD = {
    "en": re.compile(r"\b(rooms?|windows?|indoors?|purifiers?|kids?|children)\b", re.I),
    "id": re.compile(r"\b(ruang(an)?|kamar|jendela|purifier|pembersih udara|penyaring udara|anak(-anak)?)\b", re.I),
    "es": re.compile(r"\b(habitaci[oó]n(es)?|cuarto|ventanas?|interior(es)?|purificad(or|ores)|ni[ñn][oa]s?|hij[oa]s)\b", re.I),
}
OPS = {"sensor_silent", "portal_gone_stale", "repair_commons_quiet"}

# Rule ids that fail today. A rule that now passes must come off this list, so it only shrinks.
KNOWN_FAILING = [
    "air-quality/air_extreme",
    "air-quality/air_spike",
    "air-quality/air_sustained",
    "air-quality/air_unhealthy_around",
    "air-quality/air_unusual",
    "air-quality/indoor_pm25_high",
    "air-quality/indoor_spike",
    "air-quality/inside_worse_ventilate",
    "air-quality/outdoor_pm25_high",
    "air-quality/outdoor_spike",
    "air-quality/outside_worse_keep_shut",
    "coast/heavy_swell",
    "coast/sea_warm_anomaly",
    "cold-start/hotter_than_normal",
    "cold-start/sensor_vs_model",
    "daily_pulse",
    "example-cooking-hours/post_cooking_summary",
    "fire/fire_near",
    "fire/fire_upwind_near",
    "fire/smoke_arriving",
    "forecast/heat_ahead",
    "forecast/rain_ahead",
    "heat/heat_danger",
    "heat/heat_extreme",
    "heat/heat_stress_now",
    "heat/heat_sustained",
    "heat/heat_unusual",
    "heat/night_no_relief",
    "insight/agreement",
    "insight/rhythm",
    "nearby/everywhere",
    "nearby/only_here",
    "open-data-health/portal_gone_stale",
    "place/place_around",
    "season/turning",
    "sensor_silent",
    "thingdata/repair_commons_quiet",
    "trust/channel_dead",
    "trust/coverage_low",
    "trust/peer_disagreement",
]

# The same, for a community node alone: what is left once a rule has the words written for a place. Every rule
# above fails on its private message (long, or a sensor's name), which this change leaves as it is.
COMMUNITY_FAILING = [
    "air-quality/air_unhealthy_around",
    "air-quality/outdoor_pm25_high",
    "coast/heavy_swell",
    "cold-start/sensor_vs_model",
    "daily_pulse",
    "fire/fire_near",
    "fire/fire_upwind_near",
    "fire/smoke_arriving",
    "forecast/heat_ahead",
    "forecast/rain_ahead",
    "insight/rhythm",
    "nearby/everywhere",
    "nearby/only_here",
    "open-data-health/portal_gone_stale",
    "place/place_around",
    "season/turning",
    "sensor_silent",
    "thingdata/repair_commons_quiet",
    "trust/channel_dead",
    "trust/coverage_low",
    "trust/peer_disagreement",
]


def rule_problems(rule):
    """What is wrong with this rule's text, for each role and language, as a list of short strings."""
    out = []
    for k in ("home", "community"):
        kind(k)
        if not pw.is_house() and not (rule.get("community") or rule.get("feed")):
            continue                                  # run_rules says nothing for it on a community node
        msg = (rule.get("message") or rule.get("feed")) if pw.is_house() else (rule.get("community") or rule.get("feed"))
        for loc in ("en", "id", "es"):
            if not isinstance(msg, dict) or not msg.get(loc):
                out.append(f"{k}/{loc}: no text")
                continue
            text = rule_text(rule, loc)
            if len([x for x in text.split("\n") if x.strip()]) > 2:
                out.append(f"{k}/{loc}: more than two lines")
            if not pw.is_house() and HOUSEHOLD[loc].search(text):
                out.append(f"{k}/{loc}: household word {HOUSEHOLD[loc].search(text).group(0)!r}")
            if "{name}" in text and rule["id"].split("/")[-1] not in OPS and not rule["id"].startswith("trust/"):
                out.append(f"{k}/{loc}: {{name}} in a rule that is not about the node")
    kind(None)
    return out


_rules = packs.load_rules()
_bad = {r["id"]: rule_problems(r) for r in _rules}
_bad = {i: p for i, p in _bad.items() if p}
for rid in sorted(set(_bad) - set(KNOWN_FAILING)):
    check(False, f"rule {rid} {_bad[rid][:3]}")
for rid in sorted(set(KNOWN_FAILING) - set(_bad)):
    check(False, f"rule {rid} now passes: take it off KNOWN_FAILING")
_comm = {i for i, p in _bad.items() if any(x.startswith("community") for x in p)}
for rid in sorted(_comm - set(COMMUNITY_FAILING)):
    check(False, f"rule {rid} fails on a community node: {[x for x in _bad[rid] if x.startswith('community')][:3]}")
for rid in sorted(set(COMMUNITY_FAILING) - _comm):
    check(False, f"rule {rid} now passes on a community node: take it off COMMUNITY_FAILING")
check(len(_rules) > 30, f"{len(_rules)} rules rendered for en, id and es, private and community; {len(_bad)} fail today, {len(_comm)} of them on a community node")

print(f"\n{'FAILED' if fails else 'passed'}: placewords ({fails} failure{'s' if fails != 1 else ''})")
sys.exit(1 if fails else 0)
