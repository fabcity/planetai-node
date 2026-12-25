"""What could be done: one sentence for each layer, picked by the node and marked as read by somebody there.

  · the first sentence that fits is used, and one about a figure never fits a layer without one
  · a sentence the node cannot read is left out alone, and its layer stays
  · the household's own words, its own sentences and the ones it switched off survive a pack update
  · a sentence marked as read and then changed by one letter is unread again
  · an out/could.yml that cannot be read is said once, set aside and never written over
  · reading the list takes the household's token, changing it the admin's

Run: PYTHONPATH=app python3 tests/test_could.py
"""
import atexit
import copy
import logging
import os
import re
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))

TMP = Path(tempfile.mkdtemp())
atexit.register(shutil.rmtree, TMP, True)
PACK = TMP / "packs" / "made-up"
PACK.mkdir(parents=True)
os.environ["PACKS_DIR"] = str(TMP / "packs")
os.environ["PACK_OUT"] = str(TMP / "out")
os.environ["NODE_VERSION"] = "v0.94.0"
os.environ["DATABASE_URL"] = "postgresql://x:x@127.0.0.1:1/x"
os.environ["ADMIN_TOKEN"] = "test-admin"
os.environ["ACT_TOKEN"] = "test-act"
os.environ.pop("NODE_TZ", None)

import yaml                  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import settings              # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {}}
import could as C            # noqa: E402
import reading               # noqa: E402
import layers as L           # noqa: E402
import packs                 # noqa: E402

logging.getLogger("planetai.layers").setLevel(logging.CRITICAL)      # what it says about a wrong sentence is read from problems()


def say(en: str) -> dict:
    return {"en": en, "id": f"{en} (id)"}


def when(of, op, than) -> dict:
    return {"of": of, "is": op, "than": than}


S = [
    {"id": "high", "when": [when("figure", ">=", 10), when("trend", "==", "up")], "say": say("High and rising.")},
    {"id": "night", "when": [when("hour", ">=", 20)], "say": say("Night.")},
    {"id": "low", "when": [when("figure", "<", 10)], "say": say("Low.")},
    {"id": "always", "say": say("Any day.")},
]


def pick(sentences, figure, hour, trend) -> str | None:
    got = C.choose(sentences, figure, hour, trend)
    return got and got["id"]


# the first that fits wins
assert pick(S, 12, 9, "up") == "high"
assert pick(S, 10, 9, "up") == "high"
assert pick(S, 12, 22, "down") == "night", "high needs both of its conditions"
assert pick(S, 12, 9, "down") == "always"
assert pick(S, 12, 9, None) == "always", "a sentence about a trend never fits a layer without one"
assert pick(S, 3, 9, None) == "low"
assert pick(S, 0, 9, None) == "low", "0 is a figure"
assert pick(S, None, 9, None) == "always", "a sentence about a figure never fits a layer without one"
assert pick(S, None, 22, None) == "night"
assert pick(S[:1], None, 9, None) is None
assert pick([], 1, 1, "up") is None
assert pick([{"id": "zero", "when": [when("figure", "==", 0)], "say": say("None.")}], 0, 0, None) == "zero"
assert pick([{"id": "zero", "when": [when("figure", "<=", 0)], "say": say("None.")}], None, 0, None) is None
assert pick([{"id": "free", "when": [], "say": say("Free.")}], None, 0, None) == "free"
print("  the first sentence that fits is used, and one about a figure never fits a layer without one")

# a sentence the node cannot read is named, and only it goes
GOOD = {"id": "always", "say": say("Any day.")}


def bad(**over) -> dict:
    return {"id": "other", "say": say("Other."), **over}


FAULTS = [
    bad(when=[when("weather", ">", 1)]),
    bad(when=[when("figure", "~", 1)]),
    bad(when=[when("figure", ["<"], 1)]),
    bad(when=[when("figure", ">", True)]),
    bad(when=[when("figure", ">", "10")]),
    bad(when=[when("hour", ">", 24)]),
    bad(when=[when("hour", ">", 6.5)]),
    bad(when=[when("trend", ">", "up")]),
    bad(when=[when("trend", "==", "rising")]),
    bad(when=[{**when("figure", ">", 1), "for": "3d"}]),
    bad(when=[{"of": "figure", "is": ">"}]),
    bad(when="figure > 1"),
    bad(whne=[when("figure", ">", 1)]),                      # a mistyped field must not make it fit always
    bad(say={"en": "Only English."}),
    bad(say={"en": "A.", "id": "B.", "fr": "C."}),
    bad(say={"en": "A.", "id": " "}),
    bad(say={"en": "Now {value}.", "id": "Kini {value}."}),
    bad(say="Do something."),
    bad(id="own-1"),                                         # the household's own ids
    bad(id="Bad Id"),
    bad(id=None),
    "just words",
    bad(id="always"),                                        # used twice
]
for fault in FAULTS:
    said = C.problems([GOOD, fault])
    assert len(said) == 1 and len(said[0]) < 200, (fault, said)
assert C.problems(S) == [] and C.problems([{**GOOD, "say": {**GOOD["say"], "es": "Cualquier día."}}]) == []
assert len(C.problems("not a list")) == 1
assert C.sift([GOOD, *FAULTS])[0] == [GOOD]
print("  a sentence the node cannot read is named on its own")

WELL = {"key": "well", "name": {"en": "Well", "id": "Sumur", "es": "Pozo"}, "group": "water",
        "colour": "water", "drawing": {"kind": "rings"}, "figure": {"metric": "level", "unit": "m"}}


def declare(could) -> None:
    (PACK / "layers.yml").write_text(yaml.safe_dump({"layers": [{**WELL, "could": could}]}, allow_unicode=True),
                                     encoding="utf-8")


def well() -> dict:
    return next(x for x in L.load(packs.manifests()) if x["key"] == "well")


(PACK / "pack.yaml").write_text(yaml.safe_dump({"name": "Made up", "metrics": ["level"]}), encoding="utf-8")
declare([S[0], bad(when=[when("weather", ">", 1)]), S[3]])
assert [s["id"] for s in well()["could"]] == ["high", "always"], "an unknown word loses the sentence, not the layer"
declare("nothing like a list")
assert well()["could"] == []
declare(S)
assert well()["could"] == S
assert next(x for x in L.load(packs.manifests()) if x["key"] == "soil")["could"], "the node's own layer says what could be done too"
print("  a layer keeps its good sentences, and stays when it has none")

# the household's changes
KEPT = {"changed": {"well/low": say("Ours.")}, "added": {"well": [{"id": "own-1", "say": say("Own.")}]},
        "off": ["well/always"], "read": {}}
before = copy.deepcopy(S)
got = C.merged("well", S, KEPT)
assert [s["id"] for s in got] == ["own-1", "high", "night", "low"], got
assert got[3]["say"] == say("Ours.") and got[3]["when"] == S[2]["when"], "the condition stays the pack's"
assert pick(got, 3, 9, None) == "own-1", "the household's own are tried first"
updated = [dict(s, say=say(f"New words for {s['id']}.")) for s in S]
after = C.merged("well", updated, KEPT)
assert after[3]["say"] == say("Ours.") and after[1]["say"] == say("New words for high.")
assert "always" not in [s["id"] for s in after]
assert C.merged("other", S, KEPT) == S and S == before
assert C.merged("well", S, {}) == S
print("  the household's own words, additions and switched-off sentences survive a pack update")

# read, and then changed
read = {"read": {f"well/{s['id']}": {"on": "2026-01-02", "hash": C.fingerprint(s["say"])} for s in S}}
assert all(C.is_read("well", s, read) for s in S)
touched = [S[0], {**S[1], "say": {**S[1]["say"], "id": S[1]["say"]["id"] + "!"}}, S[2], S[3]]
assert [C.is_read("well", s, read) for s in touched] == [True, False, True, True]
assert not C.is_read("other", S[0], read) and not C.is_read("well", S[0], {})
print("  one letter changed and that sentence alone is unread")


class Heard(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


heard = Heard()
logging.getLogger("planetai.could").addHandler(heard)
logging.getLogger("planetai.could").propagate = False

FILE = TMP / "out" / "could.yml"
assert C.KEPT == FILE, C.KEPT
EMPTY = {"changed": {}, "added": {}, "off": [], "read": {}}
assert C.load() == EMPTY and heard.lines == []

# written by hand, `off:` and `on:` without quotes, which YAML 1.1 reads as false and true
FILE.parent.mkdir()
HAND = """\
schema: 1
changed:
  well/low: {en: Ours., id: Punya kami.}
  well/night: {en: Only English.}
added:
  well:
    - id: own-1
      say: {en: Own., id: Sendiri.}
    - id: not-own
      say: {en: No., id: Tidak.}
off:
  - well/always
read:
  well/high: {on: 2026-01-02, hash: abc}
"""
FILE.write_text(HAND, encoding="utf-8")
kept = C.load()
assert kept["off"] == ["well/always"], kept
assert kept["read"] == {"well/high": {"on": "2026-01-02", "hash": "abc"}}, kept
assert set(kept["changed"]) == {"well/low"} and [s["id"] for s in kept["added"]["well"]] == ["own-1"], kept
C.load()
assert len(heard.lines) == 2, heard.lines      # the two entries it cannot use, once each
print("  a file written by hand is read, and what it cannot use is said once")

app = FastAPI()
app.include_router(C.router)
client = TestClient(app)
ADMIN = {"Authorization": "Bearer test-admin"}
ACT = {"Authorization": "Bearer test-act"}

# a file that cannot be read is set aside and never written over
for text in ("changed: [this is: not", "- a list\n", "changed: 5\n", "schema: 2\n"):
    FILE.write_text(text, encoding="utf-8")
    heard.lines.clear()
    assert C.load() == EMPTY and C.load() == EMPTY
    assert len(heard.lines) == 1, (text, heard.lines)
    for method, path, body in (("put", "/could/well/low", {"say": say("Ours.")}),
                               ("delete", "/could/well/low", None),
                               ("post", "/could/read", {"seen": {}})):
        r = client.request(method, path, json=body, headers=ADMIN)
        assert r.status_code == 409 and "could.yml" in r.json()["detail"], (text, method, r.text)
    assert FILE.read_text(encoding="utf-8") == text, "a broken file was written over"
    assert client.get("/could", headers=ACT).status_code == 200
print("  a broken out/could.yml is said once, set aside and never written over")
FILE.unlink()

# who may read it and who may change it
ROUTES = (("get", "/could", None), ("put", "/could/well/low", {"off": True}), ("delete", "/could/well/low", None),
          ("post", "/could/read", {"seen": {}}))
for method, path, body in ROUTES:
    for headers in ({}, {"Authorization": "Bearer wrong"}):
        r = client.request(method, path, json=body, headers=headers)
        assert r.status_code == 401, (method, path, headers, r.status_code)
for method, path, body in ROUTES[1:]:
    assert client.request(method, path, json=body, headers=ACT).status_code == 401, (method, path)
assert client.get("/could", headers=ADMIN).status_code == 200
assert not FILE.exists()
print("  reading takes the household's token, changing the admin's")


def listed(key="well") -> dict:
    r = client.get("/could", headers=ACT)
    assert r.status_code == 200, r.text
    layer = next(x for x in r.json()["layers"] if x["key"] == key)
    return {s["id"]: s for s in layer["sentences"]}


layer = next(x for x in client.get("/could", headers=ACT).json()["layers"] if x["key"] == "well")
assert layer["name"] == WELL["name"] and layer["pack"] == "made-up", layer
assert list(listed()) == ["high", "night", "low", "always"]
assert all(s["read"] is None and not (s["off"] or s["own"] or s["changed"]) and s["hash"] for s in listed().values())
assert list(listed("soil")) == ["any"], "the node's own layer is listed with the packs'"


def put(sid, body, code=200, layer="well"):
    r = client.put(f"/could/{layer}/{sid}", json=body, headers=ADMIN)
    assert r.status_code == code, (layer, sid, body, r.status_code, r.text)


put("low", {"say": say("Ours.")})
assert listed()["low"]["say"] == say("Ours.") and listed()["low"]["changed"]
put("own-1", {"say": say("Own."), "when": [when("hour", "<", 6)]})
assert list(listed()) == ["own-1", "high", "night", "low", "always"] and listed()["own-1"]["own"]
assert listed()["own-1"]["when"] == [when("hour", "<", 6)]
put("own-1", {"say": say("Own, again.")})
assert listed()["own-1"]["say"] == say("Own, again.") and listed()["own-1"]["when"] == [when("hour", "<", 6)]
put("always", {"off": True})
assert listed()["always"]["off"], "a sentence switched off stays on the list, to be switched on again"
assert pick(C.merged("well", well()["could"], C.load()), None, 12, None) is None
put("always", {"off": False})
assert not listed()["always"]["off"]
put("always", {"off": True})

put("low", {"say": {"en": "Only English."}}, 422)
put("low", {"when": [when("hour", "<", 6)]}, 422)          # a pack's sentence keeps its own condition
put("own-2", {"say": say("Own."), "when": [when("weather", "<", 6)]}, 422)
put("own-2", {"off": True}, 404)
put("nothing-like-it", {"say": say("New.")}, 404)
put("low", {"say": say("Ours.")}, 404, layer="nothing-like-it")
put("low", {}, 422)
put("low", {"says": say("Ours.")}, 422)
assert client.put("/could/well/low", json=["off"], headers=ADMIN).status_code == 422
assert client.put("/could/well/low", json={"off": "yes"}, headers=ADMIN).status_code == 422

# a pack update leaves the household's words
declare(updated)
assert listed()["low"]["say"] == say("Ours.") and listed()["high"]["say"] == say("New words for high.")
assert listed()["always"]["off"] and listed()["own-1"]["say"] == say("Own, again.")
declare(S)
print("  a change, an addition and a switched-off sentence are kept through a pack update")


def seen() -> dict:
    return {f"{x['key']}/{s['id']}": s["hash"] for x in client.get("/could", headers=ACT).json()["layers"]
            for s in x["sentences"]}


shown = seen()
stale = {**shown, "well/high": "not what is there now", "well/nothing": "x"}
r = client.post("/could/read", json={"seen": stale}, headers=ADMIN)
assert r.status_code == 200 and r.json() == {"read": len(shown) - 1}, r.text
today = datetime.now(timezone.utc).date().isoformat()
assert listed()["high"]["read"] is None and listed()["low"]["read"] == today, listed()
marks = yaml.safe_load(FILE.read_text(encoding="utf-8"))["read"]
assert marks and all(set(m) == {"on", "hash"} for m in marks.values()), "the date and no name"
assert client.post("/could/read", json={"seen": seen()}, headers=ADMIN).json() == {"read": len(shown)}
assert all(s["read"] == today for s in listed().values())
assert client.post("/could/read", json={"seen": ["well/high"]}, headers=ADMIN).status_code == 422
assert client.post("/could/read", json={}, headers=ADMIN).status_code == 422

declare([{**S[0], "say": {**S[0]["say"], "en": "High and rising!"}}, *S[1:]])
assert [s["read"] for s in listed().values()] == [today, None, today, today, today], listed()
declare(S)
print("  what was shown is marked with the date, and a change in the pack unmarks that one")


def delete(sid, code=200, layer="well"):
    r = client.delete(f"/could/{layer}/{sid}", headers=ADMIN)
    assert r.status_code == code, (layer, sid, r.status_code, r.text)


delete("low")
assert listed()["low"]["say"] == say("Low.") and not listed()["low"]["changed"]
assert listed()["low"]["read"] is None, "the pack's words were not the ones read"
delete("always")
assert not listed()["always"]["off"]
delete("own-1")
assert "own-1" not in listed()
assert "well/own-1" not in yaml.safe_load(FILE.read_text(encoding="utf-8"))["read"]
delete("own-1", 404)
delete("nothing-like-it", 404)
delete("low", 404, layer="nothing-like-it")
print("  taking a change away brings the pack's sentence back")

# what the node cannot use in the file stays in it
FILE.write_text(HAND, encoding="utf-8")
put("high", {"off": True})
written = yaml.safe_load(FILE.read_text(encoding="utf-8"))
assert written["changed"]["well/night"] == {"en": "Only English."}, written
assert [s["id"] for s in written["added"]["well"]] == ["own-1", "not-own"], written
assert written["off"] == ["well/always", "well/high"], written
assert not list(FILE.parent.glob("*.part"))
print("  an entry the node cannot use is not lost when it writes")

# the node's own layers and its packs' each have a sentence that needs nothing, in English and Indonesian
for f in [ROOT / "app" / "layers.yml", *sorted((ROOT / "packs").glob("*/layers.yml"))]:
    for layer in yaml.safe_load(f.read_text(encoding="utf-8"))["layers"]:
        kept_of, wrong = C.sift(layer.get("could") or [])
        where = f"{f.parent.name}/{layer['key']}"
        assert not wrong, (where, wrong)
        assert any(not s.get("when") and s["say"].get("en") and s["say"].get("id") for s in kept_of), \
            f"{where}: no sentence without a condition"
        assert C.choose(kept_of, None, 12, None) is not None, f"{where}: an hour with no figure still has something to do"
print("  every layer of the node's packs has a sentence that needs no figure")

# the six ideas are read and marked like the sentences, under ideas/
EMPTY = reading.shape(latest={}, hydro=None, energy=None, index=None, supply=None, labs=None, labs_radius_km=50,
                      air=None, held=None, yearly=[], today=datetime.now(timezone.utc).date())
C._facts = lambda: EMPTY                                     # only the database is stood in for
r = client.get("/could", headers=ACT).json()
ideas = r["ideas"]
assert len(ideas) == 6 and all(i["read"] is None and i["layer"] and i["hash"] for i in ideas), ideas
assert all(i[part][lang] for i in ideas for part in ("title", "why", "first_step") for lang in ("en", "id")), ideas
assert all(i["title"]["id"] != i["title"]["en"] for i in ideas), "the Indonesian is its own words"
assert client.get("/could").status_code == 401
marked = client.post("/could/read", json={"seen": {f"ideas/{i['id']}": i["hash"] for i in ideas}}, headers=ADMIN)
assert marked.status_code == 200 and marked.json() == {"read": 6}, marked.text
assert all(i["read"] == today for i in client.get("/could", headers=ACT).json()["ideas"])
kept_now = yaml.safe_load(FILE.read_text(encoding="utf-8"))["read"]
assert all(set(kept_now[f"ideas/{i['id']}"]) == {"on", "hash"} for i in ideas), "the date and no name"
assert client.post("/could/read", json={"seen": {f"ideas/{ideas[0]['id']}": "other words"}}, headers=ADMIN).json() == {"read": 0}

# a changed word unmarks an idea, a changed figure does not
gap = C._ideas()[0]
assert C.idea_hash(gap) == C.idea_hash({**gap, "why": {"en": "another figure"}})
assert C.idea_hash(gap) != C.idea_hash({**gap, "first_step": {"en": gap["first_step"]["en"] + "!"}})
print("  the six ideas are marked as read in the same file, under ideas/")

print("test_could: all passed")
