"""The questions the node can answer (GET /questions): each with what it asks in three languages, which layers it
reads, and whether it works, works in part or waits, worked out from the layers' own verdicts.

Run: PYTHONPATH=app python3 tests/test_questions.py
"""
import atexit
import logging
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))

TMP = Path(tempfile.mkdtemp())
atexit.register(shutil.rmtree, TMP, True)
for src in (ROOT / "packs").iterdir():
    if src.is_dir():
        shutil.copytree(src, TMP / src.name, ignore=shutil.ignore_patterns("__pycache__"))
os.environ.update(PACKS_DIR=str(TMP), NODE_VERSION="v0.94.0", DATABASE_URL="postgresql://x:x@127.0.0.1:1/x",
                  ADMIN_TOKEN="admintok", PACKS_ENABLED="")

import settings              # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {"ACT_TOKEN": "acttok", "SHARE_LEVEL": "open"}}
import layers as L           # noqa: E402
import packs                 # noqa: E402
import questions as Q        # noqa: E402

said: list[str] = []


class Keep(logging.Handler):
    def emit(self, record):
        said.append(record.getMessage())


logging.getLogger("planetai").addHandler(Keep())
logging.getLogger("planetai").propagate = False

THREE = {"en", "es", "id"}
CORE = ["in-the-cells", "trees-near-homes", "roofed-or-paved", "walk-to", "where-the-rain-goes", "missing-from-the-map"]


def layer(key, word="usable", state="live"):
    return {"key": key, "state": state, "usable": {"word": word}}


def ask(layers_, figures=None):
    return {q["key"]: q for q in Q.answer(Q.load(packs.manifests()), layers_, figures or {})}


KEYS = ["green", "built", "satellite", "land", "sky", "water", "ground"]
every = [layer(k) for k in KEYS]

# --- the core asks ------------------------------------------------------------------------------
got = ask(every)
assert list(got) == CORE, list(got)
for q in got.values():
    assert set(q) == {"key", "ask", "state", "reads", "lacks", "answer"}, q
    assert set(q["ask"]) == THREE and all(q["ask"].values()), q
    assert q["state"] == "works" and q["lacks"] is None, q
    assert set(q["reads"]) <= set(KEYS) and q["reads"], q
print("  six core questions, in three languages, each working when every layer it reads is usable")

# --- the state comes from the layers' own verdicts ------------------------------------------------
stale = ask([layer(k, "with_care") for k in KEYS])
assert {q["state"] for q in stale.values()} == {"waits"}, stale
assert stale["walk-to"]["lacks"] == "built", stale["walk-to"]
some = ask([layer(k, "usable" if k == "built" else "with_care") for k in KEYS])
assert some["roofed-or-paved"]["state"] == "part" and some["roofed-or-paved"]["lacks"] == "satellite", some
assert some["walk-to"]["state"] == "works" and some["trees-near-homes"]["state"] == "part", some
assert some["where-the-rain-goes"]["state"] == "waits", some
# an absent layer is never read, whatever it says about itself, and nor is one the node does not have
assert ask([layer("built", state="absent")])["walk-to"]["state"] == "waits"
assert ask([])["walk-to"] == {**got["walk-to"], "state": "waits", "lacks": "built", "answer": None}
print("  stale layers never say works; some usable is part, none is waits")

# --- answers ------------------------------------------------------------------------------------
FIG = {"nearest_school_m": 340.4, "nearest_market_m": 1210.0, "built_share": 0.214, "buildings": 812.0, "green_ha": 3.25}
told = ask(every, FIG)
for key in ("walk-to", "roofed-or-paved", "in-the-cells"):
    assert set(told[key]["answer"]) == THREE, told[key]
assert "340" in told["walk-to"]["answer"]["en"] and "1210" in told["walk-to"]["answer"]["en"], told["walk-to"]
assert "21" in told["roofed-or-paved"]["answer"]["en"], told["roofed-or-paved"]
assert "812" in told["in-the-cells"]["answer"]["en"], told["in-the-cells"]
assert told["trees-near-homes"]["answer"] is None, "the node holds no figure for it, so it says nothing"
assert ask(every, {"nearest_school_m": 340.0})["walk-to"]["answer"] is None, "half a sentence is no sentence"
assert ask([layer(k, "with_care") for k in KEYS], FIG)["walk-to"]["answer"] is None, "a question that waits answers nothing"
print("  an answer is given only where the node holds every figure in it and the question does not wait")

# --- a pack adds its own, and takes it away when it is off ----------------------------------------
mine = TMP / "try-ask"
mine.mkdir()
(mine / "pack.yaml").write_text("id: try-ask\nname: Try\nversion: 0.1.0\n")
(mine / "layers.yml").write_text("""
questions:
  - key: how-loud
    ask: { en: How loud is it?, es: Cuanto ruido hay?, id: Seberapa bising? }
    reads: [built, sky]
  - key: nobody-knows
    ask: { en: A?, es: B?, id: C? }
    reads: [built, phantom]
  - key: one-language
    ask: { en: Only English? }
    reads: [built]
  - key: walk-to
    ask: { en: Mine?, es: Mia?, id: Punyaku? }
    reads: [built]
  - key: no-layers
    ask: { en: A?, es: B?, id: C? }
    reads: []
  - just a line
""")
got = ask(every)
assert list(got) == CORE + ["how-loud"], list(got)
assert got["how-loud"]["state"] == "works" and got["how-loud"]["answer"] is None, got["how-loud"]
assert got["walk-to"]["ask"]["en"] != "Mine?", "the first to take a key keeps it"
text = "\n".join(said)
for word in ("nobody-knows", "phantom", "one-language", "walk-to", "no-layers"):
    assert word in text, (word, said)
n = len(said)
ask(every)
assert len(said) == n, "a warning once, not one a request"
print("  a pack's question joins; an undeclared layer or a missing language leaves it out, said once")
# one line of `layers:` that is no layer does not take the pack's good ones with it
whole = (mine / "layers.yml").read_text()
(mine / "layers.yml").write_text("""
layers:
  - key: well
  - null
  - just a line
questions:
  - key: how-deep
    ask: { en: How deep?, es: Que hondo?, id: Seberapa dalam? }
    reads: [well]
""")
assert "well" in Q.declared() and "how-deep" in ask(every), sorted(Q.declared())
(mine / "layers.yml").write_text(whole)
print("  a broken line in a pack's layers leaves its good layers declared")

settings._cache["rows"]["PACKS_ENABLED"] = "place"
os.environ["PACKS_ENABLED"] = "place"
assert "how-loud" not in ask(every) and list(ask(every))[:6] == CORE
settings._cache["rows"].pop("PACKS_ENABLED")
os.environ["PACKS_ENABLED"] = ""
# a core question keeps standing when the pack of a layer it reads is off: that layer is not held, not unknown
(mine / "layers.yml").write_text("questions:\n  - key: rain\n    ask: { en: A?, es: B?, id: C? }\n    reads: [water]\n")
shutil.rmtree(TMP / "terrain")
assert list(ask(every))[:6] == CORE
print("  a pack switched off takes its question away")
shutil.copytree(ROOT / "packs/terrain", TMP / "terrain", ignore=shutil.ignore_patterns("__pycache__"))

# --- the route ------------------------------------------------------------------------------------
import main                  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

L.layers = lambda request=None: {"schema": "layers-v0", "layers": every}
Q.figures = lambda: FIG
c = TestClient(main.app)
for headers in ({}, {"Authorization": "Bearer wrong"}):
    r = c.get("/questions", headers=headers)
    assert r.status_code == 403 and "walk" not in r.text, (r.status_code, r.text)
settings._cache["rows"]["BACKUP_TOKEN"] = "backuptok"
r = c.get("/questions", headers={"Authorization": "Bearer backuptok"})
assert r.status_code == 401 and "walk" not in r.text, (r.status_code, r.text)
for tok in ("admintok", "acttok"):
    r = c.get("/questions", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200, (r.status_code, r.text)
    body = r.json()
    assert body["schema"] == "questions-v0" and [q["key"] for q in body["questions"]][:6] == CORE, body
print("  the household's tokens read it; a stranger and the backup token get none of it")

# --- how far each base map reaches ----------------------------------------------------------------
import json                  # noqa: E402
import basemap as B          # noqa: E402

B.OUT = TMP / "out"
(B.OUT / "ground").mkdir(parents=True)
(B.OUT / "ground/meta.json").write_text(json.dumps({"vector": {"rings_km": [300.0, 60.0, 12.0]}, "imagery": {},
                                                    "drone": {"radius_km": 2.5}}))
assert all("reach_km" not in v for v in B.ground_meta()["layers"].values()), "a base that is not on disk reaches nowhere"
for name in ("vector", "imagery", "drone"):
    (B.OUT / f"ground/{name}.mbtiles").write_bytes(b"")
reach = {k: v["reach_km"] for k, v in B.ground_meta()["layers"].items()}
assert reach == {"vector": 12.0, "imagery": 12.0, "drone": 2.5}, reach
os.environ["GROUND_DRONE_RADIUS_KM"] = "3"
(B.OUT / "ground/meta.json").write_text(json.dumps({"drone": {}}))
assert B.ground_meta()["layers"]["drone"]["reach_km"] == 3.0
(B.OUT / "ground/meta.json").write_text("{}")
assert B.ground_meta()["layers"] == {}
print("  every base the node holds says how many kilometres it reaches from the middle of its cell")
