"""What each pack brings to the page: the doors its files open, and one sentence about it.

A pack's files say what it brings. An issue gives a sheet on Now, a week on Data and a scene on the Wall. A layer
gives a sheet on Now, and Place when its drawing has a shape. A section goes to the door it declares, a readout for
an issue to that issue's sheet, and a question opens the Map. A pack that brings nothing says why: it is off, it
adds nothing yet, the node refused it, it waits for a key or a setting, or its files cannot be read."""
from __future__ import annotations

import os
from pathlib import Path

import issues
import layers as _layers
import packs
import requires
import settings

LANGS = ("en", "id", "es")
ORDER = ("now", "data", "wall", "place", "map")
NAMES = {"now": "Now", "data": "Data", "wall": "Wall", "place": "Place", "map": "Map"}

SHOWS = {"en": "It shows on {}.", "id": "Tampil di {}.", "es": "Aparece en {}."}
AND = {"en": " and ", "id": " dan ", "es": " y "}
EMPTY = {
    "off": {"en": "It is switched off on this node.", "id": "Dimatikan di node ini.",
            "es": "Está apagado en este nodo."},
    "nothing": {"en": "It adds nothing to a page of its own yet.", "id": "Belum menambah apa pun ke halaman.",
                "es": "Todavía no añade nada a la página."},
    "refused": {"en": "It needs another version of the node, so the node did not load it.",
                "id": "Butuh versi node yang lain, jadi node tidak memuatnya.",
                "es": "Necesita otra versión del nodo, así que no se cargó."},
    "waiting": {"en": "It is waiting for a key or a setting.", "id": "Masih menunggu kunci atau pengaturan.",
                "es": "Espera una clave o un ajuste."},
    "broken": {"en": "The node could not read its files.", "id": "Node tidak bisa membaca berkasnya.",
               "es": "El nodo no pudo leer sus archivos."},
}


def _asks(folder: Path) -> bool:
    """Its layers.yml holds a question with a key and the words in every language."""
    try:
        rows = packs.read_yaml(folder / "layers.yml").get("questions") or []
    except Exception:  # noqa: BLE001 — no file, or one that does not parse: no question
        return False
    return any(isinstance(r, dict) and r.get("key") and isinstance(r.get("ask"), dict)
               and all(r["ask"].get(x) for x in LANGS) for r in rows if isinstance(rows, list))


def shows(pack: dict, layers: list, issues_: list) -> list[dict]:
    """[{door, at}] for one loaded manifest, given every layer and every issue this node holds."""
    folder = Path(pack["path"])
    mine = [d["key"] for d in issues_ if d.get("pack") == folder.name]
    found = [(door, k) for k in mine for door in ("now", "data", "wall")]
    for d in layers:
        if d.get("pack") != folder.name:
            continue
        if d.get("issue") not in mine:
            found.append(("now", d["key"]))
        if (d.get("drawing") or {}).get("shape"):
            found.append(("place", d["key"]))
    for s in issues.pack_sections([pack]):
        found.append(("now" if s["stage"] == "observe" else "data", s["id"]))
        if s.get("wall"):
            found.append(("wall", s["id"]))
    declared = {d["key"] for d in issues_}
    found += [("now", k) for k in (pack.get("readouts") or {}) if k in declared]
    if _asks(folder):
        found.append(("map", None))
    out = [{"door": door, "at": f"#{door}/{k}" if k else f"#{door}"} for door, k in dict.fromkeys(found)]
    return sorted(out, key=lambda s: ORDER.index(s["door"]))


def _listed(found: list, lang: str) -> str:
    names = [NAMES[d] for d in dict.fromkeys(s["door"] for s in found)]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + AND[lang] + names[-1]


def _lacks(m: dict) -> bool:
    """A secret it declares is blank, or none of the settings that would start it is filled in."""
    keys = [k for k in (m.get("secrets") or []) if isinstance(k, str)]
    if any(not settings.get(k, "").strip() for k in keys):
        return True
    sw = m.get("switch")
    return isinstance(sw, list) and not any(settings.get(str(k), "").strip() not in ("", "0") for k in sw)


def describe(folder: Path, layers: list, issues_: list, sections: list) -> dict:
    """{shows, says} for one pack folder. `sections` is what the node keeps of every loaded pack's sections, so a
    pack whose section lost its id to another one does not claim it."""
    try:
        m = packs.read_yaml(folder / "pack.yaml")
        assert isinstance(m, dict)
    except Exception:  # noqa: BLE001 — the warning is logged where the node loads packs
        return {"shows": [], "says": EMPTY["broken"]}
    only = {p for p in settings.get("PACKS_ENABLED", "").replace(" ", "").split(",") if p}
    if requires.check((m.get("requires") or {}).get("node"), os.getenv("NODE_VERSION", "")):
        return {"shows": [], "says": EMPTY["refused"]}
    if only and folder.name not in only:
        return {"shows": [], "says": EMPTY["off"]}
    pid = m.get("id") or folder.name
    m = {**m, "id": pid, "path": str(folder), "sections": [s for s in sections if s["pack"] == pid]}
    found = shows(m, layers, issues_)
    if found:
        return {"shows": found, "says": {x: SHOWS[x].format(_listed(found, x)) for x in LANGS}}
    if _lacks(m):
        return {"shows": [], "says": EMPTY["waiting"]}
    sw = m.get("switch")
    off = isinstance(sw, str) and settings.get(sw, "0") != "1"
    return {"shows": [], "says": EMPTY["off" if off else "nothing"]}


def private(folder: Path) -> bool:
    """A pack whose own channels are all the house's own (`role: private`)."""
    try:
        rows = packs.read_yaml(folder / "channels.yml")
        return bool(rows) and all(r.get("role") == "private" for r in rows)
    except Exception:  # noqa: BLE001 — no file, or one that does not parse: not private
        return False


# What a manifest holds that names the node's keys or its folders: a reader with no token is not sent it.
HOUSEHOLD = ("secrets", "switch", "env", "path")


def told(rows: list, trusted: bool) -> list:
    """The rows of /packs or /packs/all, each installed one with its `shows` and `says`. A reader with no token gets
    no private pack and nothing under HOUSEHOLD."""
    manifests = packs.manifests()
    every = _layers.load(manifests)
    declared = list(issues.load().values())
    sections = issues.pack_sections(manifests)
    out = []
    for r in rows:
        if r.get("installed", True):
            folder = Path(r["path"]) if r.get("path") else packs.PACKS_DIR / r["id"]
            if not trusted and private(folder):
                continue
            r = {**r, **describe(folder, every, declared, sections)}
        out.append(r if trusted else {k: v for k, v in r.items() if k not in HOUSEHOLD})
    return out
