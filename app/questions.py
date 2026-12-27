"""The questions the node can answer about its ground: GET /questions.

Each question says what it asks, which layers it reads and whether it works: every one of them usable is `works`, some
is `part`, none is `waits`. The verdict is the layer's own (GET /layers), so nothing here decides how old is too old.
The node asks a few of its own, and a pack adds one with a `questions:` list in its layers.yml:

    questions:
      - key: how-loud
        ask: { en: How loud is it?, es: ..., id: ... }
        reads: [built, sky]

Only the household reads them: an answer says how far it is to the nearest school.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request

import auth
import layers
import packs

router = APIRouter()


def _ask(en: str, es: str, id_: str) -> dict:
    return {"en": en, "es": es, "id": id_}


# The id and es strings are ASSISTANT-WRITTEN and have not been read by a native speaker.
# `figures` names what the answer's sentence is filled with: a reading of the sensor `place-point`, the factor it is
# multiplied by and the decimals it is told with. The sentence is said only when the node holds every one of them.
CORE = [
    {"key": "in-the-cells", "reads": ["green", "built", "satellite"],
     "ask": _ask("What is in these cells?", "¿Qué hay en estas celdas?", "Apa yang ada di sel-sel ini?"),
     "figures": {"buildings": ("buildings", 1, 0), "green": ("green_ha", 1, 1)},
     "say": _ask("The map holds {buildings} buildings and {green} ha of green space around this node.",
                 "El mapa registra {buildings} edificios y {green} ha de zona verde alrededor de este nodo.",
                 "Peta mencatat {buildings} bangunan dan {green} ha ruang hijau di sekitar node ini.")},
    {"key": "trees-near-homes", "reads": ["green", "built", "land"],
     "ask": _ask("Which homes have no tree near?", "¿Qué casas no tienen un árbol cerca?",
                 "Rumah mana yang tidak punya pohon di dekatnya?")},
    {"key": "roofed-or-paved", "reads": ["satellite", "built", "land"],
     "ask": _ask("How much ground is roofed or paved?", "¿Cuánto suelo está techado o pavimentado?",
                 "Berapa luas tanah yang tertutup atap atau perkerasan?"),
     "figures": {"roofs": ("built_share", 100, 0)},
     "say": _ask("Buildings on the map cover {roofs}% of the ground around this node. Paving is not counted.",
                 "Los edificios del mapa cubren el {roofs}% del suelo alrededor de este nodo. No se cuenta el pavimento.",
                 "Bangunan di peta menutupi {roofs}% tanah di sekitar node ini. Perkerasan tidak dihitung.")},
    {"key": "walk-to", "reads": ["built"],
     "ask": _ask("How far is it to walk to a shop or a school?", "¿Cuánto hay que caminar hasta una tienda o una escuela?",
                 "Seberapa jauh berjalan kaki ke toko atau sekolah?"),
     "figures": {"school": ("nearest_school_m", 1, 0), "market": ("nearest_market_m", 1, 0)},
     "say": _ask("In a straight line, the nearest school on the map is {school} m away and the nearest shop for food {market} m.",
                 "En línea recta, la escuela más cercana del mapa está a {school} m y la tienda de comida más cercana a {market} m.",
                 "Dalam garis lurus, sekolah terdekat di peta berjarak {school} m dan toko bahan makanan terdekat {market} m.")},
    {"key": "where-the-rain-goes", "reads": ["sky", "water", "ground"],
     "ask": _ask("Where does the rain go?", "¿Adónde va la lluvia?", "Ke mana air hujan mengalir?")},
    {"key": "missing-from-the-map", "reads": ["built", "satellite"],
     "ask": _ask("What is the public map missing?", "¿Qué le falta al mapa público?", "Apa yang belum ada di peta publik?")},
]


def declared() -> set[str]:
    """Every layer some file declares, whether or not its pack is on. A question may read a layer this node does not
    hold, which then counts as not usable. A name no file declares is a mistake in the file that asks."""
    files = [Path(layers.__file__).with_name("layers.yml")] + sorted(packs.PACKS_DIR.glob("*/layers.yml"))
    out = set()
    for f in files:
        try:
            out |= {x["key"] for x in packs.read_yaml(f)["layers"] 
                    if isinstance(x, dict) and isinstance(x.get("key"), str)}
        except Exception:  # noqa: BLE001 — layers.load says what is wrong with a file; here it only declares nothing
            pass
    return out


def load(manifests: list[dict]) -> list[dict]:
    """The node's questions and those of every pack that is on. A wrong one is left out alone, said once."""
    asked = [(q, "the node") for q in CORE]
    for m in sorted(manifests, key=lambda m: ((Path(m["path"]) / ".wild").is_file(), Path(m["path"]).name)):
        f = Path(m["path"]) / "layers.yml"
        try:
            if not f.is_file():
                continue
            mine = (packs.read_yaml(f) or {}).get("questions") or []
            asked += [(q, Path(m["path"]).name) for q in mine]
        except Exception as e:  # noqa: BLE001
            layers._warn_once("questions: %s: layers.yml cannot be read (%s)", Path(m["path"]).name, type(e).__name__)
    known, out, taken = declared(), [], set()
    for q, who in asked:
        key = q.get("key") if isinstance(q, dict) else None
        reads = q.get("reads") if isinstance(q, dict) else None
        if not (isinstance(key, str) and key and isinstance(reads, list) and reads and all(isinstance(r, str) for r in reads)):
            layers._warn_once("questions: %s: one is left out, it needs a key and a list of layers it reads (%s)",
                              who, layers._named(key))
        elif not layers._three(q.get("ask")):
            layers._warn_once("questions: %s: %s is left out, ask needs en, es and id", who, layers._named(key))
        elif who != "the node" and set(reads) - known:
            layers._warn_once("questions: %s: %s is left out, nobody declares the layer %s", who, layers._named(key),
                              layers._named(sorted(set(reads) - known)[0]))
        elif key in taken:
            layers._warn_once("questions: %s: %s is left out, the key is already taken", who, layers._named(key))
        else:
            taken.add(key)
            out.append(q if who == "the node" else {"key": key, "ask": q["ask"], "reads": reads})
    return out


def _said(q: dict, figures: dict) -> dict | None:
    want = q.get("figures")
    if not want or any(figures.get(metric) is None for metric, _, _ in want.values()):
        return None
    with_ = {name: f"{figures[metric] * factor:.{dp}f}" for name, (metric, factor, dp) in want.items()}
    return {loc: text.format(**with_) for loc, text in q["say"].items()}


def answer(asked: list[dict], layers_: list[dict], figures: dict) -> list[dict]:
    """The answer of GET /questions from the questions, what GET /layers answered and the figures the node holds."""
    usable = {x["key"] for x in layers_ if x["state"] != "absent" and x["usable"]["word"] == "usable"}
    out = []
    for q in asked:
        lacking = [r for r in q["reads"] if r not in usable]
        state = "works" if not lacking else "waits" if len(lacking) == len(q["reads"]) else "part"
        out.append({"key": q["key"], "ask": q["ask"], "state": state, "reads": q["reads"],
                    "lacks": lacking[0] if lacking else None,
                    "answer": None if state == "waits" else _said(q, figures)})
    return out


def figures() -> dict:
    """The figures the node's own answers are filled with, from the newest reading of the map around the node. A figure
    that reading left out is absent: an older one beside it would tell of two different maps in one sentence."""
    import main                                    # noqa: PLC0415 — main imports the routers
    wanted = sorted({metric for q in CORE for metric, _, _ in q.get("figures", {}).values()})
    with main.db() as con, con.cursor() as cur:
        cur.execute("SELECT metric, value FROM readings WHERE sensor_id = 'place-point' AND metric = ANY(%s) AND ts = "
                    "(SELECT max(ts) FROM readings WHERE sensor_id = 'place-point' AND metric = ANY(%s))",
                    (wanted, wanted))
        return {r["metric"]: r["value"] for r in cur.fetchall()}


@router.get("/questions", dependencies=[Depends(auth.household("The questions need the household's token."))])
def questions(request: Request):
    got = layers.layers(request)["layers"]
    return {"schema": "questions-v0", "questions": answer(load(packs.manifests()), got, figures())}
