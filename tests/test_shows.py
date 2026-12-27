#!/usr/bin/env python3
"""What each pack brings to the page: the doors its files open, or one sentence saying why it brings nothing.
Every pack made here is made up. No database is read."""
import atexit
import os
import pathlib
import re
import shutil
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))
TMP = pathlib.Path(tempfile.mkdtemp())
atexit.register(shutil.rmtree, TMP, True)
for src in (ROOT / "packs", ROOT / "tests/fixtures/packs-try"):
    for d in src.iterdir():
        if d.is_dir():
            shutil.copytree(d, TMP / d.name, ignore=shutil.ignore_patterns("__pycache__"))


def make(pid, **files):
    """A made-up pack: each keyword is a file, `_` standing for the dot of its name."""
    d = TMP / pid
    d.mkdir()
    for name, text in {"pack_yaml": f"id: {pid}\nname: {pid}\n", **files}.items():
        (d / name.replace("_", ".")).write_text(text)


make("try-quiet", rules_yml="[]\n")
make("try-keyed", pack_yaml="id: try-keyed\nname: try-keyed\nsecrets: [TRY_KEYED_TOKEN]\n")
make("try-hosted", pack_yaml="id: try-hosted\nname: try-hosted\nswitch: [TRY_HOSTED_HOSTS]\n", adapter_py="")
make("try-switched", pack_yaml="id: try-switched\nname: try-switched\nswitch: TRY_SWITCHED_ON\n", adapter_py="")
make("try-asks", layers_yml=(
    "layers: []\nquestions:\n"
    "  - key: try-question\n    ask: {en: Where?, id: Di mana?, es: '¿Dónde?'}\n"))
make("try-half", layers_yml="layers: []\nquestions:\n  - key: half\n    ask: {en: Where?}\n")
make("try-diary", channels_yml="- { source: diary, metric: diary_pages, role: private, unit: pages }\n",
     pack_yaml="id: try-diary\nname: try-diary\nmetrics: [diary_pages]\n")

os.environ.update(PACKS_DIR=str(TMP), NODE_VERSION="v0.94.0", SHARE_LEVEL="open",
                  CHANNELS_PATH=str(ROOT / "config/channels.yml"),
                  DATABASE_URL="postgresql://x:x@127.0.0.1:1/x")
import settings                                                                  # noqa: E402

settings._cache = {"at": time.time() + 1e9, "rows": {}}

import main                                                                      # noqa: E402
import wild                                                                      # noqa: E402
from fastapi.testclient import TestClient                                        # noqa: E402

main._HOUSE["at"] = 1e12     # there is no database here to read the node's own sensors from

wild.listed = lambda: []                                     # no wild list is fetched
home = TestClient(main.app, client=("127.0.0.1", 51000))     # the household, on the machine
stranger = TestClient(main.app)                              # a reader with no token


def ask(c, path):
    r = c.get(path)
    assert r.status_code == 200, (path, r.status_code, r.text[:200])
    return r.json()


def doors(row):
    return [s["at"] for s in row["shows"]]


loaded = {p["id"]: p for p in ask(home, "/packs")}
every = {p["id"]: p for p in ask(home, "/packs/all")["packs"]}


# --- the doors a pack's files open ---------------------------------------------------------------------------------
def got(pid, *want):
    assert doors(loaded[pid]) == list(want), (pid, doors(loaded[pid]))
    assert [s["door"] for s in loaded[pid]["shows"]] == [a[1:].split("/")[0] for a in want], (pid, loaded[pid]["shows"])


got("try-beds", "#now/garden-soil", "#now/compost", "#now/try-bed-health", "#data/garden-soil", "#wall/garden-soil")
got("try-birds", "#now/birds", "#now/try-count")
got("try-blank", "#now/channel-seven")
got("try-council", "#now/motions", "#now/turnout", "#now/minutes", "#now/try-motions", "#now/try-turnout",
    "#now/try-minutes", "#place/motions")
got("try-many", "#now/bell-01", "#data/bell-01", "#wall/bell-01")
got("try-noise", "#now/noise", "#now/try-yard", "#data/noise", "#wall/noise")
got("try-tide", "#now/tide", "#now/try-tide-now", "#place/tide")
got("try-asks", "#map")
assert "#now/heat" in doors(loaded["surface-heat"]), "readouts for an issue that exists open that issue's sheet"
assert [a for a in doors(loaded["surface-heat"]) if a.startswith("#wall/")], "a section for the wall opens the wall"
assert all(loaded[p]["shows"] == every[p]["shows"] for p in loaded), "the two answers disagree"
print("  · each pack opens the doors its files declare")

# --- every address is a door the page knows ------------------------------------------------------------------------
core = (ROOT / "app/static/next-core.js").read_text()
known = re.findall(r"'(\w+)'", re.search(r"const DOORS = \[(.*?)\]", core).group(1))
said = [s for row in every.values() for s in row.get("shows", [])]
assert said and {s["door"] for s in said} <= set(known), ({s["door"] for s in said}, known)
for s in said:
    assert set(s) == {"door", "at"} and re.fullmatch(rf"#{s['door']}(/[\w.-]+)*", s["at"]), s
print("  · every address opens a door next-core.js names")


# --- a pack that brings nothing says which it is -------------------------------------------------------------------
def sentence(row):
    s = row["says"]
    assert set(s) == {"en", "id", "es"} and all(v.strip() and "\n" not in v and "Traceback" not in v for v in s.values()), s
    return s["en"]


os.environ["PACKS_ENABLED"] = ",".join(sorted(p.name for p in TMP.iterdir() if p.name != "try-birds"))
rows = {p["id"]: p for p in ask(home, "/packs/all")["packs"]}
empty = {"off": "try-birds", "nothing yet": "try-quiet", "refused": "try-newer",
         "waiting for a key": "try-keyed", "broken": "try-broken"}
for what, pid in empty.items():
    assert rows[pid]["shows"] == [], (what, rows[pid]["shows"])
assert len({sentence(rows[p]) for p in empty.values()}) == 5, {p: sentence(rows[p]) for p in empty.values()}
assert sentence(rows["try-hosted"]) == sentence(rows["try-keyed"]), "a setting that is not filled in is waited for"
assert sentence(rows["try-switched"]) == sentence(rows["try-birds"]), "a switch that is not on is off"
assert sentence(rows["try-half"]) == sentence(rows["try-quiet"]), "a question short of a language opened the map"
del os.environ["PACKS_ENABLED"]
os.environ["TRY_KEYED_TOKEN"] = "made-up"
assert sentence({p["id"]: p for p in ask(home, "/packs")}["try-keyed"]) == sentence(rows["try-quiet"])
del os.environ["TRY_KEYED_TOKEN"]
assert sentence(loaded["try-birds"]).startswith("It shows on Now"), sentence(loaded["try-birds"])
assert sentence(loaded["try-council"]) == "It shows on Now and Place.", sentence(loaded["try-council"])
print("  · off, nothing yet, refused, waiting and broken each have their own sentence")

# --- a reader with no token ----------------------------------------------------------------------------------------
assert {"try-diary"} <= set(loaded) and "try-diary" in every and loaded["try-keyed"]["secrets"] == ["TRY_KEYED_TOKEN"]
for path, answer in (("/packs", ask(stranger, "/packs")), ("/packs/all", ask(stranger, "/packs/all")["packs"])):
    text = stranger.get(path).text
    for key in ("TRY_KEYED_TOKEN", "TRY_HOSTED_HOSTS", "TRY_SWITCHED_ON", "ENERGY_HA_TOKEN", "FIRMS_MAP_KEY"):
        assert key not in text, f"{path} names {key} to a reader with no token"
    assert "try-diary" not in text, f"{path} names a private pack to a reader with no token"
    assert all("says" in p and "shows" in p for p in answer if p.get("installed", True)), path
    assert not any({"secrets", "switch", "env", "path"} & set(p) for p in answer), path
print("  · a reader with no token sees no key and no private pack")
