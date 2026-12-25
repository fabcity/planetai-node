"""What could be done: one sentence for each layer, picked by the node from the pack's list.

A layer in layers.yml holds `could`, a list of sentences. Each has an id that stays when the words change, the words,
and maybe a `when`. They are read in order and the first that holds is used; one with no `when` holds always, so it
comes last. A condition compares the layer's figure, the hour in the node's own zone, or the trend. Nothing else, and
no model writes or picks a sentence.

The household changes them in out/could.yml, the node's own folder, which a pack update does not touch: other words
for a pack's sentence, sentences of its own (tried first, their ids start `own-`), sentences switched off, and what
somebody there has read. A sentence counts as read while its words are the ones that were read, so a changed word
makes it unread again. The reader's name is never asked for.
"""
from __future__ import annotations

import hashlib
import json
import logging
import operator
import os
import re
import threading
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from fastapi import APIRouter, Body, Depends, Header, HTTPException, Request

log = logging.getLogger("planetai.could")

KEPT = Path(os.getenv("PACK_OUT", "/app/out")) / "could.yml"
LANGS = ("en", "id", "es")                   # en and id are needed, es when there is one
OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge, "==": operator.eq}
TRENDS = ("up", "down", "steady")
_ID = re.compile(r"[a-z0-9][a-z0-9-]*")

_lock = threading.Lock()
_said: set = set()


def _warn_once(msg: str, *args) -> None:
    """The file is read on every request, and a warning on every one would bury the log."""
    if (msg, args) not in _said:
        _said.add((msg, args))
        log.warning(msg, *args)


# ---------------------------------------------------------------- one sentence
def _say_problem(say) -> str | None:
    if not (isinstance(say, dict) and {"en", "id"} <= set(say) <= set(LANGS)):
        return "say needs en and id, and es when there is one"
    if not all(isinstance(v, str) and v.strip() for v in say.values()):
        return "every language of say must hold words"
    if any("{" in v for v in say.values()):
        return "a sentence has no holes to fill"
    return None


def _condition_problem(c) -> str | None:
    if not (isinstance(c, dict) and set(c) == {"of", "is", "than"}):
        return "a condition holds of, is and than"
    of, op, than = c["of"], c["is"], c["than"]
    if of not in ("figure", "hour", "trend"):
        return "of must be figure, hour or trend"
    if op not in tuple(OPS):
        return f"is must be one of {', '.join(OPS)}"
    if of == "figure" and type(than) not in (int, float):
        return "a figure is compared with a number"
    if of == "hour" and not (type(than) is int and 0 <= than <= 23):
        return "an hour is a whole number from 0 to 23"
    if of == "trend" and not (op == "==" and than in TRENDS):
        return f"a trend is == {', '.join(TRENDS)}"
    return None


def _sentence_problem(s, own: bool) -> str | None:
    if not isinstance(s, dict):
        return "it is not a mapping"
    if set(s) - {"id", "when", "say"}:
        return "a sentence holds id, when and say"      # a mistyped `when` would make it fit always
    sid = s.get("id")
    if not (isinstance(sid, str) and _ID.fullmatch(sid)):
        return "id must be lower-case letters, digits and dashes"
    if sid.startswith("own-") != own:
        return "the household's own ids start own-" if own else "ids starting own- are kept for the household"
    why = _say_problem(s.get("say"))
    if why:
        return why
    when = s.get("when", [])
    if not isinstance(when, list):
        return "when must be a list of conditions"
    return next((why for why in map(_condition_problem, when) if why), None)


def sift(could, own: bool = False) -> tuple[list[dict], list[str]]:
    """The sentences the node can use, and what is wrong with each of the others."""
    if not isinstance(could, list):
        return [], ["could must be a list of sentences"]
    good, said, ids = [], [], set()
    for i, s in enumerate(could):
        why = _sentence_problem(s, own)
        if why is None and s["id"] in ids:
            why = "its id is used twice"
        if why is None:
            ids.add(s["id"])
            good.append(s)
            continue
        sid = s.get("id") if isinstance(s, dict) else None
        said.append(f"sentence {repr(sid[:40]) if isinstance(sid, str) else i + 1}: {why}")
    return good, said


def problems(could: list) -> list[str]:
    return sift(could)[1]


# ---------------------------------------------------------------- choosing
def _holds(c: dict, now: dict) -> bool:
    value = now[c["of"]]
    return value is not None and OPS[c["is"]](value, c["than"])


def choose(sentences: list[dict], figure: float | None, hour: int, trend: str | None) -> dict | None:
    """The first sentence whose conditions all hold. A layer with no figure fits none about a figure."""
    now = {"figure": figure, "hour": hour, "trend": trend}
    return next((s for s in sentences if all(_holds(c, now) for c in s.get("when") or [])), None)


def fingerprint(say: dict) -> str:
    """Of the words in every language, so one changed letter is a different sentence."""
    return hashlib.sha256(json.dumps(say, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def is_read(layer_key: str, sentence: dict, kept: dict) -> bool:
    mark = (kept.get("read") or {}).get(f"{layer_key}/{sentence['id']}")
    return bool(mark) and mark.get("hash") == fingerprint(sentence["say"])


def _all(layer_key: str, declared: list[dict], kept: dict) -> list[dict]:
    """The household's own first, then the pack's in its order, with the household's words where it changed them."""
    changed = kept.get("changed") or {}
    own = (kept.get("added") or {}).get(layer_key) or []
    return list(own) + [{**s, "say": changed.get(f"{layer_key}/{s['id']}", s["say"])} for s in declared]


def merged(layer_key: str, declared: list[dict], kept: dict) -> list[dict]:
    off = set(kept.get("off") or [])
    return [s for s in _all(layer_key, declared, kept) if f"{layer_key}/{s['id']}" not in off]


# ---------------------------------------------------------------- out/could.yml
def _empty() -> dict:
    return {"changed": {}, "added": {}, "off": [], "read": {}}


def _open() -> tuple[dict, str | None]:
    """The file as it was written, and why it cannot be used when it cannot."""
    try:
        if not KEPT.is_file():
            return _empty(), None
        doc = yaml.safe_load(KEPT.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return _empty(), type(e).__name__
    if doc is None:
        return _empty(), None
    if not isinstance(doc, dict):
        return _empty(), "it is not a mapping"
    if doc.get("schema", 1) != 1:
        return _empty(), "its schema is not 1"
    if False in doc:                                    # YAML 1.1 reads an unquoted off: as false
        doc["off"] = doc.pop(False)
    for section, kind in (("changed", dict), ("added", dict), ("off", list), ("read", dict)):
        if doc.get(section) is None:
            doc[section] = kind()
        elif not isinstance(doc[section], kind):
            return _empty(), f"{section} is not a {'list' if kind is list else 'mapping'}"
    for mark in doc["read"].values():
        if isinstance(mark, dict):
            if True in mark:                            # and an unquoted on: as true
                mark["on"] = mark.pop(True)
            if "on" in mark:
                mark["on"] = str(mark["on"])            # an unquoted date is a date to YAML
    return doc, None


def load() -> dict:
    """What the household keeps, without the entries the node cannot use. A file that cannot be read is set aside:
    nothing of it is used and nothing is written over it."""
    doc, broken = _open()
    if broken:
        _warn_once("out/could.yml is set aside (%s): the packs' sentences stand until it is fixed or moved away",
                   broken)
        return _empty()
    out = _empty()
    for key, words in doc["changed"].items():
        why = _say_problem(words)
        if why:
            _warn_once("out/could.yml: changed %s not used: %s", repr(str(key)[:60]), why)
        else:
            out["changed"][key] = words
    for layer, own in doc["added"].items():
        out["added"][layer], said = sift(own, own=True)
        for why in said:
            _warn_once("out/could.yml: added %s: %s", repr(str(layer)[:60]), why)
    out["off"] = [x for x in doc["off"] if isinstance(x, str)]
    out["read"] = {k: m for k, m in doc["read"].items() if isinstance(m, dict) and isinstance(m.get("hash"), str)}
    return out


def _change(edit) -> None:
    """One change to the file. It edits the file as written, so an entry the node cannot use is not lost."""
    with _lock:
        doc, broken = _open()
        if broken:
            raise HTTPException(409, f"out/could.yml could not be read ({broken}). Fix it or move it away, "
                                     "then try again.")
        edit(doc)
        doc.pop("schema", None)
        KEPT.parent.mkdir(parents=True, exist_ok=True)
        part = KEPT.with_name(KEPT.name + ".part")
        part.write_text(yaml.safe_dump({"schema": 1, **doc}, allow_unicode=True, sort_keys=False, width=100),
                        encoding="utf-8")
        os.replace(part, KEPT)


# ---------------------------------------------------------------- the routes
# On no allowlist in app/auth.py, and each checks its token itself, because the SHARE_LEVEL middleware also lets
# BACKUP_TOKEN through. auth is imported where it is used: it reads the packs' allowlists.
def _household(request: Request, authorization: str = Header("")) -> None:
    from auth import ACT_TOKEN, _bearer_ok, _is_local  # noqa: PLC0415
    if not (_is_local(request) or _bearer_ok(authorization, os.getenv("ADMIN_TOKEN", "").strip(), ACT_TOKEN())):
        raise HTTPException(401, "The report's sentences need the household's token.")


def _keeper(authorization: str = Header("")) -> None:
    from auth import _admin  # noqa: PLC0415
    _admin(authorization)


router = APIRouter()


def _layers() -> list[dict]:
    import layers  # noqa: PLC0415 — layers reads the packs' sentences through this module
    import packs  # noqa: PLC0415
    return layers.load(packs.manifests())


def _layer(key: str) -> dict:
    found = next((x for x in _layers() if x["key"] == key), None)
    if found is None:
        raise HTTPException(404, "This node has no layer of that name.")
    return found


def _facts() -> dict:
    import reading  # noqa: PLC0415
    with reading._db() as con, con.transaction(), con.cursor() as cur:
        return reading.facts(cur)


def ideas_from(doc: dict, have: set) -> list[dict]:
    """Six ideas from the node's own reading, or as many as the facts allow and never under four, each with its words
    in English and Indonesian and the layer it is tied to."""
    import reading  # noqa: PLC0415
    said = {lang: reading.rules(doc, have=have, least=6, lang=lang)["avenues"] for lang in ("en", "id")}
    return [{"id": en["id"], "layer": en["layer_key"],
             **{part: {"en": en[part], "id": other[part]} for part in ("title", "why", "first_step")}}
            for en, other in zip(said["en"], said["id"])]


def _ideas() -> list[dict]:
    """The ideas as they stand now."""
    return ideas_from(_facts(), {layer["key"] for layer in _layers()})


def idea_hash(idea: dict) -> str:
    """Of what it asks somebody to do. The figures in its reason move from week to week and would unmark it."""
    return fingerprint({"title": idea["title"], "first_step": idea["first_step"]})


def idea_read(idea: dict, kept: dict) -> str | None:
    """The day somebody there read it, or None when nobody has read these words."""
    mark = (kept.get("read") or {}).get(f"ideas/{idea['id']}")
    return mark.get("on") if mark and mark.get("hash") == idea_hash(idea) else None


def _ideas_or_none() -> list[dict]:
    """A node that cannot work its ideas out still lists the layers' sentences."""
    try:
        return _ideas()
    except Exception as e:  # noqa: BLE001
        _warn_once("the ideas are not listed (%s)", type(e).__name__)
        return []


@router.get("/could", dependencies=[Depends(_household)])
def listing() -> dict:
    """Every layer's sentences as they stand, with who wrote each, whether it is off and when it was read."""
    kept = load()
    off, out = set(kept["off"]), []
    for layer in _layers():
        key = layer["key"]
        rows = []
        for s in _all(key, layer["could"], kept):
            name = f"{key}/{s['id']}"
            rows.append({"id": s["id"], "say": s["say"], "when": s.get("when") or [],
                         "own": s["id"].startswith("own-"), "changed": name in kept["changed"],
                         "off": name in off,
                         "read": kept["read"][name].get("on") if is_read(key, s, kept) else None,
                         "hash": fingerprint(s["say"])})
        out.append({"key": key, "name": layer["name"], "pack": layer["pack"], "sentences": rows})
    ideas = [{**i, "read": idea_read(i, kept), "hash": idea_hash(i)} for i in _ideas_or_none()]
    return {"layers": out, "ideas": ideas}


@router.put("/could/{layer}/{sid}", dependencies=[Depends(_keeper)])
def put(layer: str, sid: str, body: dict = Body(...)) -> dict:
    """Change the words of a sentence, add one of the household's own (an id starting own-), or switch one off and on."""
    declared = _layer(layer)["could"]
    words, when, off = body.get("say"), body.get("when"), body.get("off")
    if set(body) - {"say", "when", "off"} or not (off is None or isinstance(off, bool)):
        raise HTTPException(422, "This takes say, when and off (true or false).")
    if words is None and when is None and off is None:
        raise HTTPException(422, "Nothing to change: give say, when or off.")
    name, own = f"{layer}/{sid}", sid.startswith("own-")
    if not own and not any(s["id"] == sid for s in declared):
        raise HTTPException(404, "This layer has no sentence of that name.")
    if not own and when is not None:
        raise HTTPException(422, "A pack's sentence keeps its own condition.")
    if not own and words is not None and (why := _say_problem(words)):
        raise HTTPException(422, why)

    def edit(doc: dict) -> None:
        if own:
            mine = doc["added"].get(layer)
            mine = mine if isinstance(mine, list) else []
            old = next((s for s in mine if isinstance(s, dict) and s.get("id") == sid), None)
            if old is None and words is None:
                raise HTTPException(404, "This layer has no sentence of that name.")
            if words is not None or when is not None:
                new = {"id": sid, "say": words if words is not None else old.get("say")}
                if (kept_when := when if when is not None else (old or {}).get("when")):
                    new["when"] = kept_when
                if why := _sentence_problem(new, own=True):
                    raise HTTPException(422, why)
                doc["added"][layer] = ([new if s is old else s for s in mine] if old is not None else mine + [new])
        elif words is not None:
            doc["changed"][name] = words
        if off is True and name not in doc["off"]:
            doc["off"].append(name)
        elif off is False and name in doc["off"]:
            doc["off"].remove(name)

    _change(edit)
    return {"ok": True}


@router.delete("/could/{layer}/{sid}", dependencies=[Depends(_keeper)])
def delete(layer: str, sid: str) -> dict:
    """Take the household's change away: the pack's sentence comes back, and one of the household's own is gone."""
    declared = _layer(layer)["could"]
    name = f"{layer}/{sid}"

    def edit(doc: dict) -> None:
        if sid.startswith("own-"):
            mine = doc["added"].get(layer)
            mine = mine if isinstance(mine, list) else []
            left = [s for s in mine if not (isinstance(s, dict) and s.get("id") == sid)]
            if len(left) == len(mine):
                raise HTTPException(404, "This layer has no sentence of that name.")
            doc["added"][layer] = left
            if not left:
                del doc["added"][layer]
            doc["read"].pop(name, None)
        else:
            if not any(s["id"] == sid for s in declared):
                raise HTTPException(404, "This layer has no sentence of that name.")
            doc["changed"].pop(name, None)
        doc["off"] = [x for x in doc["off"] if x != name]

    _change(edit)
    return {"ok": True}


@router.post("/could/read", dependencies=[Depends(_keeper)])
def mark_read(body: dict = Body(...)) -> dict:
    """Mark the sentences that were shown, as `seen: {layer/id: hash}` from GET /could, with today's date. One whose
    words changed since it was shown stays unread."""
    shown = body.get("seen")
    if not isinstance(shown, dict) or set(body) != {"seen"}:
        raise HTTPException(422, "This takes seen: the hash of each sentence that was shown.")
    kept, now = load(), datetime.now(ZoneInfo(os.getenv("NODE_TZ", "").strip() or "UTC"))
    marks = {}
    for layer in _layers():
        for s in _all(layer["key"], layer["could"], kept):
            name = f"{layer['key']}/{s['id']}"
            if shown.get(name) == fingerprint(s["say"]):
                marks[name] = {"on": now.date().isoformat(), "hash": shown[name]}
    if any(str(name).startswith("ideas/") for name in shown):
        for idea in _ideas_or_none():
            name = f"ideas/{idea['id']}"
            if shown.get(name) == idea_hash(idea):
                marks[name] = {"on": now.date().isoformat(), "hash": shown[name]}
    _change(lambda doc: doc["read"].update(marks))
    return {"read": len(marks)}
